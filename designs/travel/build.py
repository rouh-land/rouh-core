"""Builds the prototype, a-poster/index.html: the shipped page, or the draft in that folder before it was shipped, with
a stand-in Rouh and made-up trips. `python designs/travel/build.py`, then open it with #<view>."""
import base64, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
def read(*names):
    for n in names:
        if os.path.exists(n):
            return open(n, encoding="utf-8").read()
sys.path.insert(0, ROOT)
from rouh import travel_pics  # noqa: E402
# A draft beside the prototype is what is being designed; it goes once it is shipped.
js = read(f"{HERE}/a-poster/page.js", f"{ROOT}/rouh/static/travelpage.js")
css = read(f"{HERE}/a-poster/page.css", f"{ROOT}/rouh/static/travelpage.css")
def data(name, kind="image/webp"):
    return f"data:{kind};base64," + base64.b64encode(open(next(p for p in (f"{HERE}/a-poster/art/{name}", f"{ROOT}/rouh/static/travelart/{name}") if os.path.exists(p)), "rb").read()).decode()
SCENES = ("snow", "sun", "city", "hills", "door", "home", "new", "list", "trips")
art = {**{n: data(n + ".webp") for n in SCENES}, **{n + "Tall": data(n + "-tall.webp") for n in SCENES},
       "case": data("case.webp"), "labels": data("labels.webp"), "things": "|".join(data(f"things-{k}.webp") for k in range(1, 16))}

L = [("Clothes", "always", "*Underwear~8 *Socks~8 *T-shirts~8 Jeans~2 *Jumper_or_hoodie Pyjamas Belt Trainers Smart_shirt Running_kit Sweatshirt Waterproof_jacket Slippers Watch Spare_laces"),
     ("Bathroom", "always", "*Toothbrush *Toothpaste Deodorant Razor_and_blades Shampoo Face_cream Nail_scissors Plasters *Contact_lenses Comb Cotton_buds Painkillers Toothpicks Hair_wax Hand_cream Ear_plugs"),
     ("Electronics", "always", "*Laptop *Laptop_charger *Phone_charger Headphones Power_bank Camera_and_its_two_spare_batteries E-reader Travel_adapter Watch_charger USB_cable Mouse Small_tripod Memory_cards"),
     ("Papers", "always", "*Travel_insurance_card Driving_licence Some_cash Spare_bank_card Passport_copy"),
     ("Winter", "switch", "*Warm_coat *Gloves Hat Scarf Thermal_top~3 Lip_balm Winter_boots"),
     ("Ski", "switch", "*Goggles Helmet *Ski_jacket *Ski_trousers Ski_socks~3 Neck_warmer Back_protector Hand_warmers Boot_bag"),
     ("Summer", "switch", "Swimsuit Sun_cream Sunglasses"), ("Beach", "switch", "Towel Flip-flops"), ("Golf", "switch", "Clubs Balls"),
     ("City", "switch", "Walking_shoes Umbrella"), ("Work", "switch", "Jacket Notebook"), ("Dog", "switch", "Lead Food Vaccination_book"),
     ("Last check", "door", "*Passport *Wallet *Keys Heating_off Windows_shut Rubbish_out")]
groups, n = [], 0
for name, when, things in L:
    items = []
    for w in things.split():
        n += 1
        b = w.startswith("*"); w, _, c = w.strip("*").partition("~")
        items.append(dict(id=f"i{n}", words=w.replace("_", " ").replace("E reader", "E-reader"), b=b, pic=travel_pics.of(dict(words=w.replace("_", " ")), dict(name=name)), n=int(c or 0), each={"8": 1, "3": .33, "2": .33}.get(c, 0), unused=w == "Back_protector", **{"in": False}))
    groups.append(dict(id="g" + name.lower().replace(" ", ""), name=name, pic=travel_pics.of_group(dict(name=name)), when=when, items=items))

page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Travel - prototype</title>
<style>
@font-face {{ font-family: "Travel Poster"; src: url({data("poster.woff2", "font/woff2")}) format("woff2"); font-weight: 900; }}
@font-face {{ font-family: "Travel Words"; src: url({data("words.woff2", "font/woff2")}) format("woff2"); font-weight: 400 800; }}
* {{ box-sizing: border-box; }} html, body {{ margin: 0; height: 100%; background: #0a0c10; }}
.layer {{ position: relative; display: flex; flex-direction: column; height: 100vh; height: 100dvh; }}
.orb {{ display: none; }}
@media (max-width: 760px) {{ .orb {{ display: block; position: fixed; left: 16px; bottom: 14px; width: 62px; height: 62px; border-radius: 50%; background: #12151c; z-index: 5; }} }}
{css}
</style></head><body>
<article id="travelView" class="layer trv-view" aria-label="Travel" style="--hide: url({data("leather.webp")}); --edge: url({data("brush.webp")}); --tool: url({data("paintbrush.webp")}); --wash: url({data("wash.webp")}); --clip: url({data("clip.webp")})">
<div id="travelBody" class="trv-body"></div><p class="trv-away" id="travelAway" role="status" hidden>No connection. What you press is kept here and saved when it is back.</p>
<div id="travelFoot"></div><div class="trv-toast" id="travelToast" role="status" hidden></div><span class="orb" aria-hidden="true"></span></article>
<script>
var UMB = {travel_pics.known('umbrella')}, RUN = {travel_pics.known('running kit')}, PARCEL = {travel_pics.PLAIN}, ART = {json.dumps(art)}, GROUPS = {json.dumps(groups)};
for (var k in ART) document.getElementById('travelBody').dataset[k] = ART[k];
function copy(x) {{ return JSON.parse(JSON.stringify(x)); }}
function make(id, place, when, away, nights, scene, weather, on, extra) {{
  return Object.assign({{ id: id, place: place, when: when, start: '2027-02-06', away: away, nights: nights, scene: scene, weather: weather, state: 'ahead', from: 'calendar', choosing: false, on: on, packed: {{}}, outs: [], nog: [], adds: [], learned: null, todo: [], like: null, copies: true }}, extra || {{}});
}}
function trip(t) {{
  var gs = copy(GROUPS), pick = function (g) {{ g.items.forEach(function (i) {{ i.in = !!t.packed[i.id]; }}); return g.items.filter(function (i) {{ return !i.unused && t.outs.indexOf(i.id) < 0; }}); }};
  var all = [].concat.apply([], gs.map(function (g) {{ return g.items; }})), used = gs.filter(function (g) {{ return g.when === 'always' || t.on.indexOf(g.name) >= 0; }});
  gs.forEach(function (g) {{ g.items.forEach(function (i) {{ if (i.each) i.n = Math.max(1, Math.round(i.each * Math.min(t.nights + 1, 10))); }}); }});
  return Object.assign({{}}, t, {{ switches: gs.filter(function (g) {{ return g.when === 'switch'; }}).map(function (g) {{ return {{ id: g.id, name: g.name, pic: g.pic, on: t.on.indexOf(g.name) >= 0 }}; }}),
    groups: used.slice().sort(function (a, b) {{ return (b.when === 'switch') - (a.when === 'switch'); }}).map(function (g) {{ return {{ id: g.id, name: g.name, pic: g.pic, items: pick(g).concat(t.adds.filter(function (a) {{ return a.group === g.id; }})) }}; }}).filter(function (g) {{ return t.nog.indexOf(g.id) < 0; }}),
    out_groups: gs.filter(function (g) {{ return t.nog.indexOf(g.id) >= 0; }}).map(function (g) {{ return {{ id: g.id, name: g.name, pic: g.pic, many: g.items.length }}; }}),
    door: pick(gs[gs.length - 1]), door_name: gs[gs.length - 1].name, out: all.filter(function (i) {{ return t.outs.indexOf(i.id) >= 0 || i.unused && t.on.indexOf('Ski') >= 0; }}).map(function (i) {{ return {{ id: i.id, words: i.words, pic: i.pic, why: i.unused ? 'unused' : '' }}; }}) }});
}}
var mode = location.hash.slice(1) || 'first', T = {{}}, H = {{ reading: false, calendar: 'on' }}, view = '';
var W = {{ low: -9, high: -1, sky: 'snow', kind: 'usual' }};
function put(t) {{ T[t.id] = t; return t; }}
var main = put(make(1, 'Zermatt', 'Sat 6 to Sat 13 February', Math.round((new Date('2027-02-06T12:00') - new Date(new Date().setHours(12, 0, 0, 0))) / 864e5), 7, 'snow', W, ['Winter', 'Ski']));
put(make(2, 'New York', 'Thu 4 to Tue 9 March', main.away + 26, 5, 'city', null, ['Winter', 'City', 'Work']));
put(make(3, 'Lisbon', 'Fri 4 to Mon 7 December', -25, 3, 'sun', null, ['Summer'], {{ state: 'done', learned: {{ missed: [{{ id: 'm1', words: 'Plug for two pins', group: 'Electronics', had: false }}], unused: [{{ id: 'u1', words: 'Umbrella', pic: UMB }}, {{ id: 'u2', words: 'Running kit', pic: RUN }}] }} }}));
[['Naxos', 'sun', '2026-07-03', 'Fri 3 to Fri 10 July'], ['Ljubljana', 'hills', '2026-05-12', 'Tue 12 to Tue 19 May'], ['Copenhagen', 'city', '2026-03-20', 'Fri 20 to Fri 27 March']].forEach(function (p, n) {{ put(make(4 + n, p[0], p[3], -200 - n, 7, p[1], null, [], {{ state: 'done', start: p[2], learned: {{ missed: [], unused: [] }} }})); }});
T[3].start = '2026-12-04';
main.todo = [{{ id: 't1', words: 'Buy ski boots', done: false }}, {{ id: 't2', words: 'Book the transfer from the airport', done: false }}];
T[3].todo = [{{ id: 't3', words: 'Ask Mira to water the plants', done: true }}];
T[2].like = {{ id: 6, place: 'Copenhagen', when: 'Fri 20 to Fri 27 March 2026', start: '2026-03-20', scene: 'city', nights: 7 }};
var first = [].concat.apply([], GROUPS.filter(function (g) {{ return g.when === 'always' || g.name === 'Winter' || g.name === 'Ski'; }}).map(function (g) {{ return g.items; }}));
function pack(n) {{ first.slice(0, n).forEach(function (i, k) {{ if (k % 7 !== 5 || n > 90) main.packed[i.id] = true; }}); main.away = 1; if (n > 30) main.todo.forEach(function (d) {{ d.done = true; }}); else main.todo[0].done = true; main.weather = {{ low: -7, high: 0, sky: 'snow', kind: 'forecast' }}; }}
if (/half|change|off|menu/.test(mode)) pack(24);
if (/packed|door|gone/.test(mode)) pack(99);
if (/door|gone/.test(mode)) {{ main.away = 0; view = '1/door'; }}
if (mode === 'gone') GROUPS[12].items.forEach(function (i) {{ main.packed[i.id] = true; }});
if (mode === 'back' || mode === 'backfull') {{ pack(99); main.state = 'back'; view = '1'; }}
if (mode === 'done') view = '3';
if (/lone/.test(mode)) {{ delete T[3]; delete T[4]; delete T[5]; delete T[6]; }}
if (mode === 'ask') {{ T[3].state = 'back'; T[3].learned = null; }}
if (mode === 'long') {{ main.place = 'San Cristóbal de las Casas'; main.scene = 'hills'; main.on = ['Summer']; main.weather = {{ low: 9, high: 22, sky: 'rain', kind: 'usual' }}; main.adds = [{{ id: 'x1', group: 'gclothes', words: 'The long waterproof coat with the hood that comes off, and its bag', pic: 18, n: 0, extra: true }}]; }}
if (mode === 'one') {{ main.weather = {{ low: 1, high: 5, sky: 'rain', kind: 'forecast' }}; main.place = 'Hamburg'; main.scene = 'city'; main.nights = 1; main.away = 1; main.on = ['Work']; main.when = 'Mon 8 to Tue 9 February'; }}
if (mode === 'left') {{ pack(24); GROUPS[0].items.slice(8, 11).forEach(function (i) {{ main.outs.push(i.id); }}); main.nog = ['gpapers', 'gwinter']; main.on = ['Ski']; }}
if (mode === 'sun') {{ main.place = 'Naxos'; main.scene = 'sun'; main.on = ['Summer', 'Beach']; main.weather = {{ low: 24, high: 31, sky: 'sun', kind: 'usual' }}; }}
if (mode === 'choosing') {{ main.choosing = true; main.on = []; main.weather = null; }}
if (mode === 'none' || mode === 'alone') {{ T = {{ 3: T[3] }}; if (mode === 'alone') {{ T = {{}}; H.calendar = 'off'; }} }}
if (/^(packing|first|half|change|menu|off|packed|left|long|one|sun|choosing|notodo|wet)$/.test(mode)) view = '1';
if (mode === 'past' || mode === 'tripsmany') view = 'past';
if (/^(tell|told|reads|new|newlike|check|missing|twin|unread)$/.test(mode)) view = 'new';
if (mode === 'tripsnone') T = {{}};
if (mode === 'tripsmany') for (var q = 0; q < 52; q++) put(make(20 + q, ['Oslo', 'Porto', 'Kotor', 'Bath'][q % 4], 'Fri 3 to Mon 6 May 2025', -600 - q, 3, ['city', 'sun', 'hills', 'snow'][q % 4], null, [], {{ state: 'done', start: '2025-05-03' }}));
if (mode === 'like' || mode === 'copied') view = '2';
if (mode === 'pick') view = '1';
if (mode === 'notodo') main.todo = [];
if (mode === 'wet') main.adds = [{{ id: 'x1', group: 'gwinter', words: 'Gymnastic rings', pic: PARCEL, n: 0, extra: true, making: true }}];
T[3] && first.slice(0, 40).forEach(function (i) {{ T[3].packed[i.id] = true; }});
if (mode === 'list' || mode === 'edit') view = 'list';
var fake = 100, RINGS = {json.dumps("data:image/webp;base64," + base64.b64encode(open(f"{HERE}/a-poster/made.webp", "rb").read()).decode())};
function line(t) {{ var w = trip(t), b = [].concat.apply([], w.groups.map(function (g) {{ return g.items; }})); return {{ id: t.id, place: t.place, when: t.when, start: t.start, scene: t.scene, state: t.state, nights: t.nights, away: t.away, left: b.filter(function (i) {{ return !i.in; }}).length, took: b.filter(function (i) {{ return i.in; }}).length, todo: t.todo.filter(function (d) {{ return !d.done; }}).length }}; }}
function every(from) {{ var all = Object.keys(T).map(function (k) {{ return T[k]; }}), over = all.filter(function (t) {{ return t.state === 'done'; }}); return {{ ahead: all.filter(function (t) {{ return t.state === 'ahead'; }}).sort(function (a, b) {{ return a.start < b.start ? -1 : 1; }}).map(line), ask: all.filter(function (t) {{ return t.state === 'back'; }}).map(line)[0] || null, past: over.slice(from, from + 40).map(line), total: over.length, calendar: H.calendar, reading: H.reading }}; }}
var READ = 0;
function span(s, n) {{ var d = new Date(s + 'T12:00'), e = new Date(s + 'T12:00'); e.setDate(e.getDate() + n); var f = function (x, m) {{ return x.toLocaleDateString('en-GB', m ? {{ weekday: 'short', day: 'numeric', month: 'long' }} : {{ weekday: 'short', day: 'numeric' }}).replace(',', ''); }}; return f(d, d.getMonth() !== e.getMonth()) + ' to ' + f(e, true); }}
window.fetch = function (path, o) {{
  var p = path.replace('/api/travel', '').slice(1), op = o && o.body ? JSON.parse(o.body) : null, out;
  if (mode === 'off' && op || mode === 'fail') return Promise.reject(new Error('down'));
  if (p === 'list') {{
    var rows = function (id) {{ return GROUPS.reduce(function (a, g) {{ return a || g.items.find(function (i) {{ return i.id === id; }}); }}, null); }}, of = function (id) {{ return GROUPS.find(function (g) {{ return g.id === id; }}); }}, gone;
    if (op) {{
      if (op.act === 'item') Object.assign(rows(op.item), op);
      if (op.act === 'add') of(op.group).items.push({{ id: 'n' + ++fake, words: op.words, pic: PARCEL, n: 0 }});
      if (op.act === 'rename') of(op.group).name = op.name;
      if (op.act === 'when') of(op.group).when = op.when;
      if (op.act === 'newgroup') GROUPS.push({{ id: 'g' + ++fake, name: op.name, when: 'switch', items: [] }});
      if (op.act === 'remove') {{ gone = {{ words: rows(op.item).words, item: rows(op.item) }}; GROUPS.forEach(function (g) {{ if (g.items.indexOf(gone.item) >= 0) gone.group = g.id; g.items = g.items.filter(function (i) {{ return i.id !== op.item; }}); }}); }}
      if (op.act === 'drop') {{ gone = {{ words: of(op.group).name, whole: of(op.group) }}; GROUPS.splice(GROUPS.indexOf(of(op.group)), 1); }}
      if (op.act === 'restore') {{ if (op.gone.whole) GROUPS.push(op.gone.whole); else of(op.gone.group).items.push(op.gone.item); }}
      if (op.act === 'move') {{ var it = rows(op.item); GROUPS.forEach(function (g) {{ g.items = g.items.filter(function (i) {{ return i !== it; }}); }}); of(op.group).items.push(it); }}
    }}
    out = {{ groups: GROUPS, note: 'Airport transfer: 555 0142', gone: gone }};
  }} else if (/^read/.test(p)) out = mode === 'unread' ? {{ failed: true }} : mode === 'reads' || Date.now() - READ < 900 ? {{ reading: true }} : {{
      place: mode === 'twin' ? 'Zermatt' : 'Lisbon', start: mode === 'missing' ? '' : mode === 'twin' ? '2027-02-06' : '2027-03-12', nights: mode === 'missing' ? null : 3, like: 0, todo: ['Buy sun cream', 'Book the train from the airport'], facts: {{ place: 'Lisbon' }},
      switches: GROUPS.filter(function (g) {{ return g.when === 'switch'; }}).map(function (g) {{ return {{ id: g.id, name: g.name, pic: g.pic, on: /Work|Beach|City/.test(g.name) }}; }}).sort(function (a, b) {{ return b.on - a.on; }}) }};
  else if (op && op.act === 'read') {{ READ = Date.now(); out = {{ key: 'k' }}; }}
  else if (!p && op) out = trip(put(make(++fake, op.place, span(op.start, op.nights), Math.round((new Date(op.start) - new Date(new Date().toDateString())) / 864e5), op.nights, 'city', null, ['City'], {{ from: 'you', start: op.start, todo: (op.todo || []).map(function (w, n) {{ return {{ id: 'r' + n, words: w, done: false }}; }}), on: op.like ? T[op.like].on : op.on ? GROUPS.filter(function (g) {{ return op.on.indexOf(g.id) >= 0; }}).map(function (g) {{ return g.name; }}) : ['City'] }})));
  else if (!p || p[0] === '?') out = every(Number((/from=(\\d+)/.exec(path) || [0, 0])[1]));
  else {{
    var t = T[parseInt(p, 10)];
    if (op) {{
      if (op.act === 'pack') t.packed[op.item] = op.on;
      if (op.act === 'group' && op.items) {{ t.outs = t.outs.filter(function (x) {{ return op.items.indexOf(x) < 0; }}).concat(op.on ? [] : op.items); }}
      else if (op.act === 'group') {{ var nm = GROUPS.find(function (g) {{ return g.id === op.group; }}).name; t.on = t.on.filter(function (x) {{ return x !== nm; }}).concat(op.on ? [nm] : []); t.nog = t.nog.filter(function (x) {{ return x !== op.group; }}).concat(op.on ? [] : [op.group]); }}
      if (op.act === 'out') {{ t.outs = t.outs.filter(function (x) {{ return x !== op.item; }}).concat(op.on ? [op.item] : []); GROUPS.forEach(function (g) {{ g.items.forEach(function (i) {{ if (i.id === op.item && !op.on) i.unused = false; }}); }}); }}
      if (op.act === 'add') t.adds.push({{ id: 'x' + ++fake, group: op.group, words: op.words, pic: PARCEL, n: 0, extra: true, making: true, born: Date.now() }});
      if (op.act === 'todo') t.todo.forEach(function (d) {{ if (d.id === op.item) d.done = op.on; }});
      if (op.act === 'todo_add') t.todo.push({{ id: op.item, words: op.words, done: !!op.on }});
      if (op.act === 'todo_out') t.todo = t.todo.filter(function (d) {{ return d.id !== op.item; }});
      if (op.act === 'copy') {{ t.had = {{ on: t.on, like: t.like, packed: t.packed }}; t.on = T[op.from].on; t.like = null; t.packed = {{}}; }}
      if (op.act === 'uncopy') Object.assign(t, t.had);
      if (op.act === 'unlike') t.like = null;
      if (op.act === 'again') t.packed = {{}};
      if (op.act === 'dismiss') t.state = 'gone';
      if (op.act === 'undismiss') t.state = 'ahead';
      if (op.act === 'days') {{ t.place = op.place; t.nights = op.nights; }}
      if (op.act === 'done') {{ t.state = 'done'; t.learned = {{ missed: op.missed.map(function (w) {{ return {{ id: w, words: w, group: 'Clothes' }}; }}), unused: op.unused.map(function (u) {{ return {{ id: u, words: first.find(function (i) {{ return i.id === u; }}).words, pic: first.find(function (i) {{ return i.id === u; }}).pic }}; }}) }}; }}
      var was = t.learned; if (op.act === 'reopen') {{ t.state = 'back'; t.learned = null; }}
      if (op.act === 'out' && t.learned) t.learned.unused = t.learned.unused.filter(function (u) {{ return u.id !== op.item; }}), t.learned.missed = t.learned.missed.filter(function (m) {{ return m.id !== op.item; }});
    }}
    t.adds.forEach(function (a) {{ if (a.making && a.born && Date.now() - a.born > 6000) {{ a.making = false; a.pic = RINGS; if (/fail/i.test(a.words)) {{ a.pic = PARCEL; a.unpainted = true; }} }} }});
    out = trip(t); out.added = 'x' + fake;
    if (op && op.act === 'reopen') {{ out.missed = was.missed.map(function (m) {{ return m.words; }}); out.was = was.unused.map(function (u) {{ return u.id; }}); }}
  }}
  out = copy(out);
  return new Promise(function (ok) {{ setTimeout(ok, 30); }}).then(function () {{ return {{ ok: true, status: 200, json: function () {{ return Promise.resolve(out); }} }}; }});
}};
</script><script>{js}</script><script>
window.RouhTravelHost = {{ go: function (v) {{ window.RouhTravel.shown(v); }} }};
new ResizeObserver(function (s) {{ s[0].target.setAttribute('data-cq', s[0].contentRect.width <= 720 ? 'trv-max-720' : ''); }}).observe(document.getElementById('travelBody'));
try {{ localStorage.removeItem('rouh-travel-unsaved'); }} catch (e) {{ /* none */ }}
window.RouhTravel.shown(view);
var click = function (q) {{ var b = document.querySelector(q); if (b) b.click(); }};
setTimeout(function () {{
  if (mode === 'change') click('[data-act="change"]');
  if (mode === 'pick') click('[data-act="copy"]') || (click('[data-act="menu"]'), click('.trv-menu [data-act="copy"]'));
  if (mode === 'copied') click('[data-copy]');
  var write = function (words) {{ var x = document.getElementById('travelText'); x.value = words; x.dispatchEvent(new Event('input', {{ bubbles: true }})); }}, WORDS = 'Your booking is confirmed.\\nHotel Aurora, Lisbon\\nCheck-in Fri 12 March 2027, check-out Mon 15 March 2027, 1 room, 2 guests\\n\\nTwo days of work and a day at the beach. Buy sun cream, and book the train from the airport.';
  if (/^(told|reads|check|missing|twin|unread|newlike)$/.test(mode)) write(WORDS);
  if (/^(told|reads)$/.test(mode)) {{ var c = document.createElement('canvas'); c.width = 585; c.height = 900; var g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, 585, 900); g.fillStyle = '#1f5f8b'; g.fillRect(0, 0, 585, 190); g.fillStyle = '#fff'; g.font = '700 64px sans-serif'; g.fillText('Boarding', 40, 120); g.fillStyle = '#222'; g.font = '700 90px sans-serif'; g.fillText('ZRH  LIS', 40, 340); g.font = '44px sans-serif'; g.fillText('12 March, 07:25', 40, 440); g.fillText('Seat 14A', 40, 510);
    c.toBlob(function (b) {{ var d = new DataTransfer(); d.items.add(new File([b], 'boarding.png', {{ type: 'image/png' }})); var i = document.getElementById('travelPhoto'); i.files = d.files; i.dispatchEvent(new Event('change', {{ bubbles: true }})); if (mode === 'reads') setTimeout(function () {{ click('[form="travelTell"]'); }}, 250); }}); }}
  if (/^(check|missing|twin|unread|newlike)$/.test(mode)) click('[form="travelTell"]');
  if (mode === 'newlike') setTimeout(function () {{ click('[data-like]:not([data-like="0"])'); }}, 2000);
  if (mode === 'menu') click('[data-act="menu"]');
  if (mode === 'off') click('[data-pack][aria-pressed="false"]');
  if (mode === 'edit') click('[data-edit]');
  if (mode === 'backfull') {{ click('[data-never="i10"]'); click('[data-never="i15"]'); document.getElementById('travelMissed').value = 'Plug for two pins'; click('[data-act="missed"]'); }}
}}, 300);
addEventListener('hashchange', function () {{ location.reload(); }});
</script></body></html>"""
open(f"{HERE}/a-poster/index.html", "w", encoding="utf-8").write(page)
print(len(page) // 1024, "KB")
