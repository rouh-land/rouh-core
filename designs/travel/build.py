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
js = read(f"{ROOT}/rouh/static/travelpage.js") if "Travel Poster" in read(f"{ROOT}/rouh/static/travelpage.js") else read(f"{HERE}/a-poster/page.js")
css = read(f"{ROOT}/rouh/static/travelpage.css") if "Travel Poster" in read(f"{ROOT}/rouh/static/travelpage.css") else read(f"{HERE}/a-poster/page.css")
ART = f"{ROOT}/rouh/static/travelart" if os.path.exists(f"{ROOT}/rouh/static/travelart/things-1.webp") else f"{HERE}/a-poster/art"
def data(name, kind="image/webp"):
    return f"data:{kind};base64," + base64.b64encode(open(f"{ART}/{name}", "rb").read()).decode()
SCENES = ("snow", "sun", "city", "hills", "door", "home", "new", "list")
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
<article id="travelView" class="layer trv-view" aria-label="Travel" style="--hide: url({data("leather.webp")}); --edge: url({data("brush.webp")})">
<div id="travelBody" class="trv-body"></div><p class="trv-away" id="travelAway" role="status" hidden>No connection. What you press is kept here and saved when it is back.</p>
<div id="travelFoot"></div><div class="trv-toast" id="travelToast" role="status" hidden></div><span class="orb" aria-hidden="true"></span></article>
<script>
var UMB = {travel_pics.known('umbrella')}, RUN = {travel_pics.known('running kit')}, PARCEL = {travel_pics.PLAIN}, ART = {json.dumps(art)}, GROUPS = {json.dumps(groups)};
for (var k in ART) document.getElementById('travelBody').dataset[k] = ART[k];
function copy(x) {{ return JSON.parse(JSON.stringify(x)); }}
function make(id, place, when, away, nights, scene, weather, on, extra) {{
  return Object.assign({{ id: id, place: place, when: when, start: '2027-02-06', away: away, nights: nights, scene: scene, weather: weather, state: 'ahead', from: 'calendar', choosing: false, on: on, packed: {{}}, outs: [], adds: [], learned: null }}, extra || {{}});
}}
function trip(t) {{
  var gs = copy(GROUPS), pick = function (g) {{ g.items.forEach(function (i) {{ i.in = !!t.packed[i.id]; }}); return g.items.filter(function (i) {{ return !i.unused && t.outs.indexOf(i.id) < 0; }}); }};
  var all = [].concat.apply([], gs.map(function (g) {{ return g.items; }})), used = gs.filter(function (g) {{ return g.when === 'always' || t.on.indexOf(g.name) >= 0; }});
  gs.forEach(function (g) {{ g.items.forEach(function (i) {{ if (i.each) i.n = Math.max(1, Math.round(i.each * Math.min(t.nights + 1, 10))); }}); }});
  return Object.assign({{}}, t, {{ switches: gs.filter(function (g) {{ return g.when === 'switch'; }}).map(function (g) {{ return {{ id: g.id, name: g.name, pic: g.pic, on: t.on.indexOf(g.name) >= 0 }}; }}),
    groups: used.slice().sort(function (a, b) {{ return (b.when === 'switch') - (a.when === 'switch'); }}).map(function (g) {{ return {{ id: g.id, name: g.name, items: pick(g).concat(t.adds.filter(function (a) {{ return a.group === g.id; }})) }}; }}),
    door: pick(gs[gs.length - 1]), door_name: gs[gs.length - 1].name, out: all.filter(function (i) {{ return t.outs.indexOf(i.id) >= 0 || i.unused && t.on.indexOf('Ski') >= 0; }}).map(function (i) {{ return {{ id: i.id, words: i.words, pic: i.pic, why: i.unused ? 'unused' : '' }}; }}) }});
}}
var mode = location.hash.slice(1) || 'first', T = {{}}, H = {{ reading: false, calendar: 'on' }}, view = '';
var W = {{ low: -9, high: -1, sky: 'snow', kind: 'usual' }};
function put(t) {{ T[t.id] = t; return t; }}
var main = put(make(1, 'Zermatt', 'Sat 6 to Sat 13 February', 36, 7, 'snow', W, ['Winter', 'Ski']));
put(make(2, 'New York', 'Thu 4 to Tue 9 March', 62, 5, 'city', null, ['Winter', 'City', 'Work']));
put(make(3, 'Lisbon', 'Fri 4 to Mon 7 December', -25, 3, 'sun', null, ['Summer'], {{ state: 'done', learned: {{ missed: [{{ id: 'm1', words: 'Plug for two pins', group: 'Electronics', had: false }}], unused: [{{ id: 'u1', words: 'Umbrella', pic: UMB }}, {{ id: 'u2', words: 'Running kit', pic: RUN }}] }} }}));
[['Naxos', 'sun', '2026-07-03'], ['Ljubljana', 'hills', '2026-05-12'], ['Copenhagen', 'city', '2026-03-20']].forEach(function (p, n) {{ put(make(4 + n, p[0], 'Fri 3 to Fri 10 July', -200 - n, 7, p[1], null, [], {{ state: 'done', start: p[2], learned: {{ missed: [], unused: [] }} }})); }});
T[3].start = '2026-12-04';
var first = [].concat.apply([], GROUPS.filter(function (g) {{ return g.when === 'always' || g.name === 'Winter' || g.name === 'Ski'; }}).map(function (g) {{ return g.items; }}));
function pack(n) {{ first.slice(0, n).forEach(function (i, k) {{ if (k % 7 !== 5 || n > 90) main.packed[i.id] = true; }}); main.away = 1; main.weather = {{ low: -7, high: 0, sky: 'snow', kind: 'forecast' }}; }}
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
if (mode === 'left') GROUPS[4].items.forEach(function (i) {{ main.outs.push(i.id); }});
if (mode === 'sun') {{ main.place = 'Naxos'; main.scene = 'sun'; main.on = ['Summer', 'Beach']; main.weather = {{ low: 24, high: 31, sky: 'sun', kind: 'usual' }}; }}
if (mode === 'choosing') {{ main.choosing = true; main.on = []; main.weather = null; }}
if (mode === 'none' || mode === 'alone') {{ T = {{ 3: T[3] }}; if (mode === 'alone') {{ T = {{}}; H.calendar = 'off'; }} }}
if (mode === 'new') view = 'new';
if (mode === 'list' || mode === 'edit') view = 'list';
function home() {{
  var all = Object.keys(T).map(function (k) {{ return trip(T[k]); }}).filter(function (t) {{ return t.state !== 'gone'; }}), ahead = all.filter(function (t) {{ return t.state === 'ahead'; }});
  return Object.assign({{}}, H, {{ trip: ahead[0] || null, others: ahead.slice(1), past: all.filter(function (t) {{ return t.state === 'done'; }}), ask: all.filter(function (t) {{ return t.state === 'back'; }})[0] || null }});
}}
var fake = 100;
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
  }} else if (!p && op) out = trip(put(make(++fake, op.place, span(op.start, op.nights), Math.round((new Date(op.start) - new Date(new Date().toDateString())) / 864e5), op.nights, 'city', null, ['City'], {{ from: 'you' }})));
  else if (!p) out = home();
  else {{
    var t = T[parseInt(p, 10)];
    if (op) {{
      if (op.act === 'pack') t.packed[op.item] = op.on;
      if (op.act === 'group') {{ var nm = GROUPS.find(function (g) {{ return g.id === op.group; }}).name; t.on = t.on.filter(function (x) {{ return x !== nm; }}).concat(op.on ? [nm] : []); }}
      if (op.act === 'out') {{ t.outs = t.outs.filter(function (x) {{ return x !== op.item; }}).concat(op.on ? [op.item] : []); GROUPS.forEach(function (g) {{ g.items.forEach(function (i) {{ if (i.id === op.item && !op.on) i.unused = false; }}); }}); }}
      if (op.act === 'add') t.adds.push({{ id: 'x' + ++fake, group: op.group, words: op.words, pic: PARCEL, n: 0, extra: true }});
      if (op.act === 'again') t.packed = {{}};
      if (op.act === 'dismiss') t.state = 'gone';
      if (op.act === 'undismiss') t.state = 'ahead';
      if (op.act === 'days') {{ t.place = op.place; t.nights = op.nights; }}
      if (op.act === 'done') {{ t.state = 'done'; t.learned = {{ missed: op.missed.map(function (w) {{ return {{ id: w, words: w, group: 'Clothes' }}; }}), unused: op.unused.map(function (u) {{ return {{ id: u, words: first.find(function (i) {{ return i.id === u; }}).words, pic: first.find(function (i) {{ return i.id === u; }}).pic }}; }}) }}; }}
      var was = t.learned; if (op.act === 'reopen') {{ t.state = 'back'; t.learned = null; }}
      if (op.act === 'out' && t.learned) t.learned.unused = t.learned.unused.filter(function (u) {{ return u.id !== op.item; }}), t.learned.missed = t.learned.missed.filter(function (m) {{ return m.id !== op.item; }});
    }}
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
  if (mode === 'menu') click('[data-act="menu"]');
  if (mode === 'off') click('[data-pack][aria-pressed="false"]');
  if (mode === 'edit') click('[data-edit]');
  if (mode === 'backfull') {{ click('[data-never="i10"]'); click('[data-never="i15"]'); document.getElementById('travelMissed').value = 'Plug for two pins'; click('[data-act="missed"]'); }}
}}, 300);
addEventListener('hashchange', function () {{ location.reload(); }});
</script></body></html>"""
open(f"{HERE}/a-poster/index.html", "w", encoding="utf-8").write(page)
print(len(page) // 1024, "KB")
