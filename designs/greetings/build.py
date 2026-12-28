"""Builds a-cards/index.html, the one direction, from the page's own script and styles with made-up people and a
stand-in for /api/greetings. Views by hash: '' list, #11 one person, #31 present ideas, #people, #brief, and
#one, #none, #many, #fail, #looking, #empty for the states. Run: python3 designs/greetings/build.py"""
import json, pathlib, urllib.parse
here = pathlib.Path(__file__).resolve().parent
root = here.parents[1]
shipped = root / "rouh/static/greetingspage.js"
draft = here / "a-cards/page.js"  # while a new look is being designed; gone once it ships
js = (draft if draft.exists() else shipped).read_text()
css = (draft if draft.exists() else shipped).with_suffix(".css").read_text()

def art(body):
    return "data:image/svg+xml," + urllib.parse.quote('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300"><rect width="400" height="300" fill="#fff"/>' + body + "</svg>")
P = {
 "oil": art('<rect x="172" y="40" width="56" height="40" rx="6" fill="#3a2f28"/><rect x="150" y="80" width="100" height="180" rx="14" fill="#b8783a"/><rect x="162" y="130" width="76" height="80" fill="#f3e9da"/>'),
 "shawl": art('<path d="M70 60h260l-40 190H110z" fill="#7a2f45"/><path d="M96 90h208M102 130h196M110 170h180" stroke="#e7c7a0" stroke-width="8"/>'),
 "frame": art('<rect x="90" y="40" width="220" height="220" fill="#6b4a2f"/><rect x="110" y="60" width="180" height="180" fill="#dfe8ee"/><circle cx="170" cy="140" r="28" fill="#8aa4b4"/><circle cx="235" cy="150" r="22" fill="#5f7d8f"/>'),
 "pot": art('<path d="M130 130h140l-18 130H148z" fill="#c2623f"/><path d="M200 130C150 90 170 50 200 30c30 20 50 60 0 100z" fill="#3f7d4f"/>'),
}
def portrait(back, skin, hair, top, long):
    """A made-up face, drawn."""
    return art_sq(f'<rect width="200" height="200" fill="{back}"/>' + (f'<path d="M48 96c0-40 24-62 52-62s52 22 52 62v70H48z" fill="{hair}"/>' if long else "")
        + f'<path d="M28 200c4-40 34-52 72-52s68 12 72 52z" fill="{top}"/><rect x="84" y="120" width="32" height="40" rx="14" fill="{skin}"/><ellipse cx="100" cy="96" rx="36" ry="42" fill="{skin}"/>'
        + f'<path d="M62 92c-2-34 16-50 38-50s42 14 38 50c-8-22-22-28-38-28s-30 8-38 28z" fill="{hair}"/><path d="M88 114q12 10 24 0" fill="none" stroke="#7b3b2e" stroke-width="4" stroke-linecap="round"/>')
def art_sq(body):
    return "data:image/svg+xml," + urllib.parse.quote('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">' + body + "</svg>")
F = {"Elena": portrait("#c9b7a1", "#f0c7a8", "#b9b4b0", "#7a3f55", True), "Marko": portrait("#8fb0a4", "#d9a47f", "#2f2420", "#2c4a5e", False),
     "Iva Moreno": portrait("#e0a98f", "#e8b792", "#3c241b", "#f0e6d8", True), "Noor": portrait("#a9b8d0", "#c98f66", "#1f1a1a", "#c2623f", True)}
ME = "She has a card, a birthday and six meetings with you."
def g(i, name, occ, day, when, text, **k):
    return dict(dict(id=i, name=name, occasion=occ, day=day, when=when, text=text, copied=False, feast="", age=0, example=False, ideas=None, person=None, photo=F.get(name, ""), away=0), **k)
today = [g(11, "Iva Moreno", "name_day", "d0", "today", "Честит имен ден, Ива! Днес кафето е от мен 😄", feast="Ivanovden",
           person={"key": "p11", "name": "Iva Moreno", "as": "close", "why": "You were in touch 14 times in the last year."}),
         g(16, "Ivaylo Haugen", "name_day", "d0", "today", "Честит имен ден, Ивайло!", feast="Ivanovden")]
soon = [g(12, "Danail Brandt", "birthday", "d1", "tomorrow", "Честит рожден ден, Дани! Още много километри на две колела.", age=41, away=1),
        g(13, "Tatyana Okafor", "name_day", "d5", "Monday, 12 January", "Честит имен ден, Таня! Да си жива, здрава и все така усмихната.", feast="Tatyanovden", away=5),
        g(14, "Bartholomew Fitzgerald-Oyelaran", "birthday", "d5", "Monday, 12 January", "Happy birthday, Bart! I hope today has good food, good people and not one single slide about quarterly planning in it.", age=50, away=5)]
family = [dict(id=31, name="Elena", when="Tuesday, 24 February", age=70, ideas=True), dict(id=0, name="Marko", when="Monday, 16 March", age=0, ideas=False), dict(id=0, name="Papi", when="Sunday, 23 May", age=80, ideas=False),
          dict(id=0, name="Oskar", when="Friday, 17 September", age=6, ideas=False), dict(id=0, name="Noor", when="", age=0, ideas=False)]
for f in family:
    f["photo"] = F.get(f["name"], "")
earlier = [g(1, "Stefka Lindqvist", "name_day", "e", "27 December", "Честит имен ден, Стефке!", copied=True, feast="Stefanovden"),
           g(2, "Stefan Arden", "name_day", "e", "27 December", "Честит имен ден, Стефане! Да си жив и здрав!", feast="Stefanovden")]
ideas = dict(state="ready", known="Little is known about her taste: she liked the argan oil you brought back, she keeps a garden, and she is in most of your family photos.", items=[
 dict(title="Argan face oil, 50 ml", price="€24", why="The kind she already uses. A safe one.", shop="oils.example", url="https://oils.example/argan", picture=P["oil"]),
 dict(title="Wool shawl, handwoven", price="€68", why="She is cold in the evenings and sits outside anyway.", shop="weavers.example", url="https://weavers.example/shawl", picture=P["shawl"]),
 dict(title="A framed photo from last summer", price="from €19", why="You have the photo. She does not.", shop="prints.example", url="https://prints.example/frame", picture=P["frame"]),
 dict(title="Dwarf lemon tree in a clay pot", price="€45", why="For the garden, and it can come indoors in winter.", shop="garden.example", url="https://garden.example/lemon", picture=P["pot"]),
 dict(title="Two tickets for the opera on 28 February", price="", why="Nothing Rouh has read says she likes opera, but it is four days after the day and near her home.", guess=True, shop="opera.example", url="https://opera.example", picture="")])
mum = g(31, "Elena", "birthday", "m", "Tuesday, 24 February", "Честит рожден ден, мамо! Да си ни жива и здрава. Тортата е от мен, свещите ги броиш ти 😄", age=70, example=True, ideas=ideas,
        person={"key": "p31", "name": "Elena", "as": "family", "why": "Your mother, from her contact card."})
names = ["Ivan Petersen", "Yoana Castellanos", "Ivanka Dlamini", "Yordan Lindgren", "Yanko Whitfield", "Vanya Sørensen", "Ivo Marchetti", "Yoan Abernathy", "Ivana Kowalczyk", "Jan Verstraete"]
many = [g(50 + i, n, "name_day", "d0", "today", "Честит имен ден, " + w + "!", feast="Ivanovden", copied=i == 0) for i, (n, w) in enumerate(zip(names, ["Иване", "Йоана", "Ванче", "Йордане", "Янко", "Ваня", "Иво", "Йоане", "Ивана", "Яне"]))]
WHY = {12: "In your calendar 9 times in the last year, and their birthday is in your calendar.", 13: "In your calendar 6 times in the last year.",
       14: "Their birthday is on the contact, and you wrote down who they are to you.", 16: "In your mail 21 times in the last year."}
for x in today + soon:
    x["person"] = x["person"] or {"key": "p%s" % x["id"], "name": x["name"], "as": "close", "why": WHY[x["id"]]}
people = [mum["person"], {"key": "p32", "name": "Marko", "as": "family", "why": "Your brother, from his contact card."}, {"key": "p33", "name": "Papi", "as": "family", "why": "Your father, as you wrote on the contact."}, {"key": "p34", "name": "Oskar", "as": "family", "why": "Your son, as you wrote on the contact."}, {"key": "p35", "name": "Noor", "as": "family", "why": "Your sister, as you wrote on the contact."}, *[x["person"] for x in today + soon],
          {"key": "p15", "name": "Gregor Vance", "as": "brief", "why": "You picked this."}]
book = people + [{"key": "p%d" % n, "name": x, "as": "brief", "why": "Seldom in touch in the last year."} for n, x in ((61, "Barthold Nyström"), (62, "Tamsin Reyes"), (63, "Oskar Lindgren"))]
DATA = dict(book=book, list=dict(today=today, soon=soon, family=family, earlier=earlier), items={str(x["id"]): x for x in today + soon + [mum] + many}, people=dict(people=people), many=many)
for x in earlier:
    DATA["items"][str(x["id"])] = x
for x in DATA["items"].values():
    x["person"] = x["person"] or {"key": "p%s" % x["id"], "name": x["name"], "as": "close", "why": "In your calendar 5 times in the last year."}

for x in book:
    x["photo"] = F.get(x["name"], "")
for x in DATA["items"].values():
    x["person"]["photo"] = x["photo"]

html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Birthdays - prototype</title>
<style>
:root {{ color-scheme: dark; --bg:#0a0c10; --panel:#12161c; --line:#232a34; --line-soft:#1b2129; --text:#e7ecf3; --dim:#8d9aac;
  --dimmer:#6f7b8b; --accent:#5ec2ff; --accent-ink:#04121c; --accent-soft:rgba(94,194,255,.14); --good:#57d9a3; --warn:#f2b45e;
  --focus:#ffd76a; --shadow:0 1px 2px rgba(0,0,0,.5),0 12px 30px rgba(0,0,0,.35); --radius:14px; --radius-s:9px;
  --sans:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; }}
@media (prefers-color-scheme: light) {{ :root {{ color-scheme: light; --bg:#f4f6f9; --panel:#ffffff; --line:#d5dbe3; --line-soft:#e4e8ee;
  --text:#111821; --dim:#4f5b6b; --dimmer:#5f6b7a; --accent:#0b6aa8; --accent-ink:#ffffff; --accent-soft:rgba(11,106,168,.10);
  --good:#137a4f; --warn:#8a5600; --focus:#b07800; --shadow:0 1px 2px rgba(0,0,0,.08),0 12px 30px rgba(0,0,0,.12); }}
}}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; background: var(--bg); color: var(--text); font-family: var(--sans); }}
.layer {{ display: flex; flex-direction: column; min-height: 100vh; max-width: 980px; margin: 0 auto; padding: 0 20px; }}
.run-head {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 14px 0 10px; }}
.run-head h1 {{ margin: 0; font-size: 18px; }}
.layer-x {{ width: 44px; height: 44px; border-radius: 50%; border: 1px solid var(--line); background: var(--panel); color: var(--text); font-size: 22px; cursor: pointer; }}
[hidden] {{ display: none !important; }}
.b {{ max-width: 640px; display: grid; gap: 14px; }} .b h2 {{ font-size: 17px; margin: 0; }}
.b .when {{ margin: 0 0 8px; font-size: 13px; color: var(--accent); font-weight: 600; }} .b .when span {{ color: var(--dim); font-weight: 400; }}
.b .card {{ padding: 14px 16px; border-radius: 9px; border: 1px solid color-mix(in srgb, var(--accent) 55%, var(--line)); background: var(--panel); }}
.b .feast {{ margin: 0 0 8px; font-size: 14px; color: var(--dim); }} .b .gree-name {{ font-size: 15px; }}
.b .other {{ margin-left: 18px; font-size: 13.5px; color: var(--dim); }} .b .other p {{ margin: 0 0 4px; }}
@media (max-width: 640px) {{ .layer {{ padding: 0 16px; }} }}
{css}
.gree-wrap {{ display: block; }} .gree-body {{ overflow: visible; }}  /* the page scrolls here, not the layer */
</style></head>
<body>
<article class="layer gree-view" id="page" aria-label="Birthdays">
  <div class="run-head"><h1>Birthdays and name days</h1><button class="layer-x" type="button" aria-label="Close and go back to the canvas">&times;</button></div>
  <div class="gree-wrap"><div id="greetingsBody" class="gree-body"></div></div>
</article>
<article class="layer gree-view" id="brief" aria-label="Morning brief" hidden>
  <div class="run-head"><h1>Morning brief</h1><button class="layer-x" type="button" aria-label="Close and go back to the canvas">&times;</button></div>
  <div class="b"><h2>Birthdays and name days</h2>
    <div class="other"><p>Yesterday</p><p>No birthdays or name days.</p></div>
    <div class="card"><p class="when">Today <span>Wednesday, 7 January</span></p><p class="feast">Name day: Ivanovden</p>
      <div id="briefList" style="display:grid;gap:18px"></div></div>
    <div class="other"><p>Tomorrow</p><p>Danail Brandt, will be 41</p></div>
    <p style="margin:0"><a class="gree-btn quiet on" style="margin-left:-12px" href="#">All birthdays and messages</a></p>
  </div>
</article>
<script>
var DATA = {json.dumps(DATA, ensure_ascii=False)};
var mode = '';
function everybody() {{ var o = DATA.list.today.concat(DATA.list.soon, DATA.many); for (var k in DATA.items) o.push(DATA.items[k]); return o; }}
function wanted(l) {{ return l.filter(function (g) {{ return !g.person || g.person.as !== 'brief'; }}); }}
window.fetch = function (path, opts) {{
  var p = path.replace('/api/greetings', ''), body = opts && opts.body ? JSON.parse(opts.body) : null, out;
  if (mode === 'fail') return Promise.resolve({{ ok: false, status: 500, json: function () {{ return Promise.resolve({{ error: 'The birthdays could not be read.' }}); }} }});
  if (p === '') out = mode === 'none' ? Object.assign({{}}, DATA.list, {{ today: [] }}) : mode === 'one' ? Object.assign({{}}, DATA.list, {{ today: DATA.list.today.slice(0, 1) }}) : mode === 'many' ? Object.assign({{}}, DATA.list, {{ today: DATA.many }})
    : mode === 'empty' ? {{ today: [], soon: [], family: [], earlier: [] }} : Object.assign({{}}, DATA.list, {{ today: wanted(DATA.list.today), soon: wanted(DATA.list.soon) }});
  else if (p === '/people') out = DATA.people;
  else if (p.indexOf('/find') === 0) out = {{ people: DATA.book.filter(function (x) {{ return x.name.toLowerCase().indexOf(decodeURIComponent(p.split('q=')[1]).toLowerCase()) >= 0; }}) }};
  else if (p === '/person') {{ out = {{ ok: true }}; everybody().forEach(function (x) {{ if (x.person && x.person.key === body.key) x.person.as = body.as; }}); DATA.book.concat(DATA.people.people).forEach(function (x) {{ if (x.key === body.key) x.as = body.as; }}); }}
  else {{
    out = DATA.items[p.slice(1)];
    var same = everybody().filter(function (g) {{ return g.id === out.id; }});
    if (body && body.act === 'copied') same.forEach(function (g) {{ g.copied = true; }});
    if (body && body.act === 'edit') same.forEach(function (g) {{ g.text = body.text; g.copied = false; }});
    if (body && body.act === 'other') {{ same.forEach(function (g) {{ g.text = 'Happy birthday, Bart! Enjoy every minute of it.'; g.copied = false; }}); }}
    if (mode === 'looking') out = Object.assign({{}}, out, {{ ideas: {{ state: 'looking' }} }});
    if (mode === 'failed') out = Object.assign({{}}, out, {{ ideas: {{ state: 'failed', note: 'Rouh found nothing worth showing this time.' }} }});
  }}
  return new Promise(function (ok) {{ setTimeout(ok, body && body.act === 'other' ? 700 : 0); }}).then(function () {{
    return {{ ok: true, status: 200, json: function () {{ return Promise.resolve(JSON.parse(JSON.stringify(out))); }} }}; }});
}};
new ResizeObserver(function (s) {{ var w = s[0].contentRect.width; s[0].target.setAttribute('data-cq', [330, 620].filter(function (n) {{ return w <= n; }}).map(function (n) {{ return 'gree-max-' + n; }}).join(' ')); }}).observe(document.getElementById('greetingsBody'));
window.RouhGreetingsHost = {{ go: function (v) {{ location.hash = v; }} }};
</script>
<script>{js}</script>
<script>
// Rouh is dark only; the prototype also shows the light tokens, for the person whose machine is light.
var light = matchMedia('(prefers-color-scheme: light)');
function theme() {{ document.querySelectorAll('.gree-view').forEach(function (v) {{ if (light.matches) v.dataset.theme = 'light'; else delete v.dataset.theme; }}); }}
light.addEventListener('change', theme); theme();
</script>
<script>
function route() {{
  var h = location.hash.slice(1), m = {{ none: '', one: '', many: '', fail: '', empty: '', looking: '31', failed: '31' }};
  document.getElementById('page').hidden = h === 'brief';
  document.getElementById('brief').hidden = h !== 'brief';
  mode = h in m ? h : '';
  if (h !== 'brief') return window.RouhGreetings.shown(h in m ? m[h] : h);
  var l = document.getElementById('briefList');
  l.innerHTML = '';
  DATA.list.today.forEach(function (g) {{
    var d = document.createElement('div');
    d.innerHTML = '<a class="gree-name" href="#' + g.id + '">' + g.name + '</a>';
    d.appendChild(window.RouhGreetings.messageLine(g));
    l.appendChild(d);
  }});
}}
addEventListener('hashchange', route);
route();
</script>
</body></html>
"""
out = here / "a-cards/index.html"
out.write_text(html)
print(out, len(html))
