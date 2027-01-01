/* The server of the prototype: an invented export, and the same answers the real one gives. Nothing here is anybody's. */
(function () {
  Object.defineProperty(document.getElementById('notion'), 'activeElement', { get: () => document.activeElement });
  const OPEN = [
    ['travel', 'Travel', 83, 41, 'app', ''], ['habits', 'Habits and routines', 24, 0, 'app', ''],
    ['cooking', 'Recipes and cooking', 61, 38, 'app', ''], ['watch', 'Books and films', 64, 12, 'app', ''],
    ['goals', 'Goals', 22, 2, 'copy', ''], ['people', 'People', 148, 20, 'people', ''],
    ['tasks', 'Tasks and projects', 231, 9, 'task', ''], ['meetings', 'Meetings', 20, 0, 'memory', ''],
    ['lookup', 'Things to look up', 83, 6, 'copy', ''],
    ['in:900', 'Olive Studio', 240, 30, 'keep', ''], ['in:1200', 'Библиотека с идеи за къщата на морето и всичко около нея', 228, 4, 'keep', ''], ['in:1500', 'University', 138, 11, 'keep', ''],
    ['research', 'Research and old notes', 104, 3, 'keep', 'Old notes and articles'], ['few', 'Single pages', 55, 1, 'keep', '']];
  const G = OPEN.map(([id, name, pages, files, suggest, why]) => ({ id, name, pages, files, suggest, why, want: suggest === 'keep' ? 'keep' : '', auto: suggest === 'keep', own: 0, runs: [], base: pages }));
  const LOCKED = 225, state = (location.hash || '#').slice(1);
  const TITLES = ['Lisbon in May', 'Packing list', 'Hotels we liked', 'Ferry times', 'Почивка в Гърция', 'A very long title about the week in the mountains with everybody, the cabin, the food and who drives', 'Passport copies', 'Train passes', 'Winter trip', 'Ideas for autumn'];
  const SAID = { copy: (g) => `All ${g.base} pages are in one new task.`, app: () => 'The pages are in a new task, and a job is building the app from them now.', task: () => '164 new tasks are in the project From Notion.', people: () => '96 contacts added.', memory: (g) => `${g.base} notes are in Rouh’s memory.` };
  const LOOK = { copy: (g, n) => `${n} pages and ${g.files} pictures are copied into one new task, “${g.name} from Notion”.`, app: (g, n) => `${n} pages are copied into one new task, and a job builds an app from them.`, task: () => '164 new tasks in the project From Notion.', people: () => '96 people are added to your iCloud contacts.', memory: (g, n) => `${n} notes go into Rouh’s memory.` };
  const NOTE = { task: '67 are done in Notion and are left out.', people: '52 have no phone, email or birthday, and are left out. Whoever is in your contacts already is left alone.' };
  const at = (id) => G.find((g) => g.id === id);
  const plan = () => { const now = Date.now(); G.forEach((g) => g.runs.forEach((r) => { if (r.state === 'doing') { r.done = Math.min(r.total, Math.round((now - r.t) / 40)); if (r.done >= r.total && state !== 'work') { r.state = 'done'; } } if (r.state === 'undoing' && now - r.t > 1500) { g.runs = []; g.want = ''; } }));
    return { can: { app: true, copy: true, task: true, people: state !== 'nocontacts', memory: true }, locked: LOCKED, groups: G.map((g) => { const ran = g.runs.length ? g.base - g.own : 0, left = g.pages - ran; return Object.assign({}, g, { ran, left, there: g.runs.some((r) => r.state !== 'done') ? 0 : ran, stopped: g.runs.some((r) => r.state === 'failed') ? ran : 0, ready: ['keep', 'out', ''].includes(g.want) ? 0 : left - g.own, undecided: g.want ? 0 : left - g.own, chosen: !!g.want && !g.auto }); }) }; };
  const run = (g, want, st, done) => { g.want = want; g.runs = [{ id: G.indexOf(g) + 1, title: want === 'app' ? 'The app is being built' : '', want, state: st, done: done == null ? g.pages : done, total: g.pages, t: Date.now() - (done || 0) * 40, said: SAID[want](g), undo: want === 'people' ? '96 contacts are taken out of your iCloud contacts.' : want === 'task' ? '164 tasks are deleted.' : 'The task “' + g.name + ' from Notion” is deleted, with the copies in it.', error: 'Rouh could not write to the disk. 61 of 148 are done, and they stay.', link: want === 'memory' ? '' : want === 'people' ? '/contacts' : '/task/240', link_name: want === 'people' ? 'Open contacts' : want === 'task' ? 'Open the project' : 'Open the task' }]; };
  if (['some', 'over'].includes(state)) { at('travel').want = 'app'; at('goals').want = 'copy'; at('people').want = 'people'; at('people').own = 3; at('cooking').want = 'out'; }
  if (state === 'all' || state === 'over') G.forEach((g) => { g.want = g.want || g.suggest; });
  if (state === 'work') { run(at('travel'), 'copy', 'done'); run(at('people'), 'people', 'doing', 61); }
  if (state === 'done') G.forEach((g) => { if (g.suggest !== 'keep') run(g, g.suggest, 'done'); });
  if (state === 'failed') { run(at('people'), 'people', 'failed', 61); }
  const pages = (q) => { const g = at(q.topic), under = q.under !== '', after = q.after === '' ? 0 : Number(q.after), total = under ? 6 : Math.min(g.pages, 90), out = []; for (let i = after; i < Math.min(total, after + 40); i++) out.push({ n: (under ? Number(q.under) * 10 : 1000) + i, title: TITLES[i % TITLES.length] + (i > 9 ? ' ' + Math.ceil(i / 10) : ''), kind: i % 9 === 4 ? 'database' : 'page', pages: !under && i % 5 === 1 ? 6 : 0, files: i % 7 === 2 ? 3 : 0, opens: !under && i % 5 === 1, want: g.own && i < 3 ? 'keep' : g.want, ran: !!g.runs.length, where: '' }); return { items: out, next: after + 40 < total ? after + 40 : null }; };
  const TEXT = 'Status: Booked\nDates: 4 to 11 May\n\nWe fly in **late on Sunday**, so the first night is near the airport. The rest is in [Hotels we liked](page:1002).\n\n## What to bring\n\n- [x] Passports\n- [ ] The good shoes\n- [ ] A book each\n    - One for the beach\n\n| Day | Where | Who books |\n|---|---|---|\n| Monday | The tram and the castle | Mira |\n| Tuesday | The sea | Ivo |\n\n> Ask for the room on the top floor.\n\n1. Ring the hotel\n2. Pay the rest\n';
  const ANSWERS = {
    state: () => ({ lock: true, imports: [{ uid: 'u1', name: 'Export.zip', size: 4e8, state: 'ready', pages: 1726, locked: LOCKED, locked_files: 4, made_at: Date.now() / 1000 - 9000, counts: { files: 1846, faults: 0, parts_gone: 0, twice: 0 } }] }),
    plan: plan, pages: pages, read: (q) => ({ n: Number(q.n), title: TITLES[q.n % 10], kind: 'page', text: TEXT, where: 'Travel', pages: 0, want: '', ran: false }),
    choose: (b) => { if (b.ns) { const g = at('travel'); g.own = b.want ? b.ns.length : 0; } else { at(b.topic).want = b.want || (at(b.topic).auto ? 'keep' : ''); } return plan(); },
    look: () => ({ parts: plan().groups.filter((g) => g.ready).map((g) => ({ topic: g.id, want: g.want, name: g.name, makes: 1, pages: g.ready, said: LOOK[g.want](g, g.ready), note: NOTE[g.want] || '' })) }),
    start: (b) => { b.parts.forEach(([t, w]) => run(at(t), w, 'doing', 0)); return plan(); }, undo: (b) => { G.forEach((g) => g.runs.forEach((r) => { if (r.id === b.run) { r.state = 'undoing'; r.t = Date.now(); } })); return plan(); },
    problems: () => ({ items: [], next: null, locked: 0 }), lock: () => ({}), sealed: async (q) => ({ pieces: [await shut(TEXT, 'u1:' + q.n + ':0:1')], more: false }),
    locked: async (q) => ({ items: await Promise.all([0, 1, 2, 3].map(async (i) => ({ n: 9000 + i, key: '', about: await shut(JSON.stringify({ t: ['Session notes', 'Blood tests', 'Morning pages', 'Logins'][i] }), 'u1:' + (9000 + i)), kind: 'page', opens: false }))), next: null }),
    keys: () => ({ keys: [], next: null }), free: () => ({})
  };
  const b64 = (raw) => btoa(String.fromCharCode(...raw)), unb64 = (t) => Uint8Array.from(atob(t), (c) => c.charCodeAt(0)), KEY = b64(new Uint8Array(32));
  async function shut(words, about) { const iv = new Uint8Array(12), k = await crypto.subtle.importKey('raw', new Uint8Array(32), 'AES-GCM', false, ['encrypt']); return b64(new Uint8Array([...iv, ...new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv: iv, additionalData: new TextEncoder().encode(about) }, k, new TextEncoder().encode(words)))])); }
  // The PIN here is 1234.
  window.RouhDreamLock = { macState: async () => null, b64: b64, unb64: unb64, unwrap: async (kind, words) => words === '1234' ? new Uint8Array(32) : null, open: async () => ({ proof: 'x' }), unsealText: async () => KEY };
  window.fetch = async (path, init) => {
    const u = new URL(path, 'https://x.example'), word = u.pathname.split('/').pop(), b = init.body ? JSON.parse(init.body) : Object.fromEntries(u.searchParams);
    await new Promise((ok) => setTimeout(ok, 30));
    if (u.pathname.includes('dream-journal')) return new Response(JSON.stringify({ ways: [{ kind: 'passphrase', pin: true }] }));
    return new Response(JSON.stringify(await ANSWERS[word](b)), { status: 200 });
  };
})();
