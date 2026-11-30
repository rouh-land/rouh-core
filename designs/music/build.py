"""Builds the Music prototype: one folder per state, each a self-contained page with Rouh's
tokens, the page's own musicpage.css and musicpage.js from src/, and a stand-in for Rouh's
/api/music answering from one made-up DATA object (made-up names only)."""
import json
from pathlib import Path

HERE = Path(__file__).parent
CSS = (HERE / "src/musicpage.css").read_text()
JS = (HERE / "src/musicpage.js").read_text()

def art(seed, letters):
    hues = ["#2f6f9f", "#7a4fa0", "#a0603a", "#3d8a6a", "#8a3d55", "#5a6a8a", "#6f7f3a", "#38707a"]
    c = hues[seed % len(hues)]
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><rect width='100' height='100' fill='{c}'/>"
           f"<circle cx='72' cy='30' r='{18 + seed % 9}' fill='rgba(255,255,255,.18)'/>"
           f"<text x='10' y='88' font-family='sans-serif' font-size='26' font-weight='700' fill='rgba(255,255,255,.85)'>{letters}</text></svg>")
    import urllib.parse
    return "data:image/svg+xml," + urllib.parse.quote(svg)

def track(i, name, artists, album, ms):
    return {"uri": f"spotify:track:t{i}", "id": f"t{i}", "name": name, "artists": artists, "album": album,
            "cover": art(i, album[:2].upper()), "duration_ms": ms, "kind": "track",
            "line": f"{artists}, {album}"}

TRACKS = [
    track(1, "Slow Harbour Lights", "Mira Calden", "Low Tide Hours", 247000),
    track(2, "Paper Moons Over the Northern Ring Road at Four in the Morning (Extended Night Mix)",
          "The Velvet Understatement Orchestra and Friends", "Very Long Album Title for Testing Wrapping, Deluxe Edition", 412000),
    track(3, "Glass Garden", "Ostrava Fields", "Greenhouse", 198000),
    track(4, "Copper Rain", "Lena Moraes", "Weather Notes", 223000),
    track(5, "Quiet Engine", "North Pier", "Harbour", 265000),
    track(6, "Morning Without Phones", "Mira Calden", "Low Tide Hours", 201000),
    track(7, "Satellites", "Ostrava Fields", "Greenhouse", 233000),
]
LISTS_NAMES = ["Running", "Calm evenings", "Dinner with friends", "Focus, no words", "Road trip 2026", "Kids' car songs",
               "Sunday cooking", "Old favourites", "Late night jazz", "Workout fast", "Rainy day", "Summer 2025",
               "Piano only", "Morning coffee", "Discover later", "Bulgarian classics", "Wedding dance floor",
               "Sleep", "Party warm-up", "Acoustic covers", "Saved from radio", "Long drives", "Garden work",
               "A very long playlist name that keeps going to check what a phone does with it"]
LISTS = [{"id": f"p{i}", "uri": f"spotify:playlist:p{i}", "name": n, "count": (i * 7) % 61 + 3, "mine": i % 6 != 5,
          "owner": "Spotify" if i % 6 == 5 else "", "cover": art(i + 3, n[:2].upper())} for i, n in enumerate(LISTS_NAMES)]
DEVICES = [
    {"id": "d-rouh", "name": "Rouh", "type": "Speaker", "active": True, "volume": 62, "can_volume": True, "home": True},
    {"id": "d-phone", "name": "Phone", "type": "Smartphone", "active": False, "volume": 100, "can_volume": False, "home": False},
    {"id": "d-mac", "name": "Studio laptop", "type": "Computer", "active": False, "volume": 40, "can_volume": True, "home": False},
]

def player(item, playing=True, dev=0, progress=96000):
    d = dict(DEVICES[dev]); d["active"] = True
    return {"playing": playing, "device": d, "item": item, "progress_ms": progress, "shuffle": False, "repeat": "context"}

STATES = {
    "a-playing": {"connected": True, "account": {"name": "Alex Example", "product": "premium"}, "home": "Rouh", "home_found": True,
                  "player": player(TRACKS[0]), "saved": True, "devices": DEVICES},
    "a-long-phone": {"connected": True, "account": {"name": "Alex Example", "product": "free"}, "home": "Rouh", "home_found": True,
                     "player": player(TRACKS[1], playing=False, dev=1, progress=301000), "saved": False,
                     "devices": [dict(DEVICES[0], active=False), dict(DEVICES[1], active=True), DEVICES[2]]},
    "a-idle": {"connected": True, "account": {"name": "Alex Example", "product": "premium"}, "home": "Rouh", "home_found": False,
               "player": None, "saved": False, "devices": [dict(DEVICES[1], active=False)]},
    "a-lapsed": {"connected": False, "lapsed": True, "said": "Spotify needs connecting again: Spotify would no longer renew Rouh's sign-in.",
                 "setup": {"client_id": "0123456789abcdef0123456789abcdef", "redirect": "https://rouh.example/auth/spotify/callback", "can_set": True}},
    "a-connect": {"connected": False, "setup": {"client_id": "", "redirect": "https://rouh.example/auth/spotify/callback", "can_set": True}},
}

FAKE = r"""
(function(){
  var D = window.__DATA;
  var LISTS = window.__LISTS, TRACKS = window.__TRACKS;
  var queue = TRACKS.slice(2);
  var SAVED = {}; if (D.saved && D.player) SAVED[D.player.item.uri] = true;
  var ITEMS = {};
  function items(l) { if (!ITEMS[l.id]) { var a = []; for (var i = 0; i < l.count; i++) a.push(TRACKS[(i + l.id.length) % TRACKS.length]); ITEMS[l.id] = a; } return ITEMS[l.id]; }
  function byUri(u) { return TRACKS.filter(function(t){return t.uri===u;})[0]; }
  function syncSaved() { D.saved = !!(D.player && D.player.item && SAVED[D.player.item.uri]); }
  function ok(o){ return Promise.resolve(new Response(JSON.stringify(o), {status:200, headers:{'Content-Type':'application/json'}})); }
  function bad(o, s){ return Promise.resolve(new Response(JSON.stringify(o), {status:s||400, headers:{'Content-Type':'application/json'}})); }
  window.fetch = function(url, opts){
    url = String(url); opts = opts || {};
    var body = opts.body ? JSON.parse(opts.body) : {};
    if (url === '/api/music' && (!opts.method || opts.method === 'GET')) { syncSaved(); return ok(D); }
    if (url === '/api/music/playlists') return ok({items: LISTS});
    if (url.indexOf('/api/music/playlist?') === 0) {
      var id = decodeURIComponent(url.split('id=')[1]);
      var l = LISTS.filter(function(x){return x.id===id;})[0];
      var its = items(l);
      return ok({id:l.id, uri:l.uri, name:l.name, mine:l.mine, items: its.slice(0, 12),
                 note: its.length > 12 ? 'The first 12 of ' + its.length + ' songs.' : ''});
    }
    if (url === '/api/music/queue') return ok({now: D.player ? D.player.item : null, next: D.player ? queue : []});
    if (url.indexOf('/api/music/search') === 0) {
      var q = decodeURIComponent(url.split('q=')[1]).toLowerCase();
      if (q === 'zzz') return ok({tracks:[],albums:[],artists:[],playlists:[]});
      return ok({tracks: TRACKS.slice(0,5), albums: [{uri:'spotify:album:a1',name:'Low Tide Hours',line:'Album, Mira Calden',cover:TRACKS[0].cover,kind:'album'}],
                 artists:[{uri:'spotify:artist:r1',name:'Mira Calden',line:'Artist',cover:TRACKS[5].cover,kind:'artist'}],
                 playlists:[{uri:'spotify:playlist:x1',name:'Calm harbour mornings',line:'Playlist, by Spotify',cover:TRACKS[3].cover,kind:'playlist'}]});
    }
    if (url === '/api/music/app') { D.setup.client_id = body.client_id; return ok(Object.assign({said:'Saved. Now press Connect Spotify.'}, D)); }
    if (url === '/api/music') {
      var p = D.player, said = '';
      if (body.action === 'pause') { p.playing = false; }
      else if (body.action === 'play') { if (p) p.playing = true; }
      else if (body.action === 'next') { var nx = queue.shift(); if (nx) { queue.push(p.item); p.item = nx; p.progress_ms = 0; } }
      else if (body.action === 'previous') { p.progress_ms = 0; }
      else if (body.action === 'seek') { p.progress_ms = body.ms; }
      else if (body.action === 'volume') { p.device.volume = body.percent; }
      else if (body.action === 'shuffle') { p.shuffle = body.on; }
      else if (body.action === 'repeat') { p.repeat = body.mode; }
      else if (body.action === 'save') { if (body.on) SAVED[body.uri] = true; else delete SAVED[body.uri]; said = body.on ? 'Saved to Liked Songs.' : 'Taken out of Liked Songs.'; }
      else if (body.action === 'add') { var l = LISTS.filter(function(x){return x.id===body.playlist;})[0]; items(l).push(byUri(body.uri) || TRACKS[0]); l.count = items(l).length; said = 'Added to ' + l.name + '.';
        return ok({ok:true, said:said, undo:{action:'remove', playlist:l.id, uri:body.uri}}); }
      else if (body.action === 'remove') { var l2 = LISTS.filter(function(x){return x.id===body.playlist;})[0];
        var at = items(l2).map(function(t){return t.uri;}).indexOf(body.uri); if (at >= 0) items(l2).splice(at, 1); l2.count = items(l2).length;
        return ok({ok:true, said:'Removed ' + (body.name||'it') + ' from ' + l2.name + '.', undo:{action:'add', playlist:l2.id, uri:body.uri}}); }
      else if (body.action === 'create') { LISTS.unshift({id:'pn'+LISTS.length, uri:'spotify:playlist:new', name:body.name, count: body.uri?1:0, mine:true, cover:''}); said = 'Made the playlist ' + body.name + '.'; }
      else if (body.action === 'queue') { queue.unshift(TRACKS.filter(function(t){return t.uri===body.uri;})[0] || TRACKS[3]); said = 'Added ' + (body.name||'it') + ' to the queue.'; }
      else if (body.action === 'transfer') { D.devices.forEach(function(d){ d.active = d.id === body.device; });
        var dv = D.devices.filter(function(d){return d.active;})[0];
        if (!D.player) D.player = {playing:true, device:dv, item:TRACKS[0], progress_ms:0, shuffle:false, repeat:'off'};
        else { D.player.device = dv; D.player.playing = true; } said = 'Playing on ' + dv.name + '.'; }
      else if (body.action === 'play_uri') {
        var hit = byUri(body.uri);
        if (!hit && body.uri.indexOf(':playlist:') > 0) { var pl = LISTS.filter(function(x){return x.uri===body.uri;})[0]; hit = pl ? items(pl)[0] : null; }
        if (!hit && body.uri.indexOf(':album:') > 0) hit = TRACKS[0];
        if (!hit) hit = TRACKS[3];
        if (!D.player) { D.devices[0].active = true; D.player = {playing:true, device:D.devices[0], item:hit, progress_ms:0, shuffle:false, repeat:'off'}; }
        D.player.item = hit; D.player.playing = true; D.player.progress_ms = 0; }
      return ok({ok:true, said:said});
    }
    if (url === '/api/music/disconnect') return ok({said:'Disconnected.'});
    return bad({error:'Not in the prototype.'}, 404);
  };
})();
"""

TOKENS = """
:root { color-scheme: dark; --bg:#0a0c10; --panel:#12161c; --panel-2:#161b22; --line:#232a34; --line-soft:#1b2129; --text:#e7ecf3;
  --dim:#8d9aac; --dimmer:#64707f; --accent:#5ec2ff; --accent-ink:#04121c; --accent-soft:rgba(94,194,255,.14);
  --good:#57d9a3; --warn:#f2b45e; --bad:#ff7a70; --focus:#ffd76a; --radius:14px; --radius-s:9px;
  --shadow:0 1px 2px rgba(0,0,0,.5),0 12px 30px rgba(0,0,0,.35);
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
@media (prefers-color-scheme: light) { :root { color-scheme: light; --bg:#f6f7f9; --panel:#ffffff; --panel-2:#f0f2f5; --line:#d6dbe2;
  --line-soft:#e4e8ed; --text:#141a22; --dim:#4f5b6b; --dimmer:#6b7686; --accent:#0a6fb0; --accent-ink:#ffffff;
  --accent-soft:rgba(10,111,176,.10); --good:#13795b; --warn:#9a5b00; --bad:#b3261e; --focus:#8a5a00;
  --shadow:0 1px 2px rgba(0,0,0,.08),0 12px 30px rgba(0,0,0,.10); } .msc-view { --msc-tile: rgba(0,0,0,.04); } }
html, body { margin:0; background:var(--bg); color:var(--text); font-family:var(--sans); font-size:15px; }
.shell { display:grid; grid-template-columns: minmax(0,1fr) 560px; min-height:100vh; }
.chat { border-left:1px solid var(--line); background:var(--panel); padding:16px; color:var(--dim); font-size:13px; }
@media (max-width: 1100px) { .shell { grid-template-columns: minmax(0,1fr); } .chat { display:none; } }
article { display:flex; flex-direction:column; padding:16px 20px; min-height:100vh; box-sizing:border-box; }
.run-head { display:flex; align-items:center; gap:12px; margin-bottom:16px; }
.run-head h3 { margin:0; font-size:18px; flex:1; }
.layer-x { width:44px; height:44px; border-radius:999px; border:1px solid var(--line); background:transparent; color:var(--text); font-size:22px; cursor:pointer; }
@media (max-width: 640px) { article { padding:12px 16px; } }
"""

for name, data in STATES.items():
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Music - {name}</title><style>{TOKENS}{CSS}</style></head><body>
<div class="shell"><article id="musicView" class="msc-view" aria-label="Music">
<div class="run-head"><h3>Music</h3><button id="musicClose" class="layer-x" type="button" aria-label="Close">&times;</button></div>
<div class="msc-wrap"><div id="musicBody" class="msc-body"></div></div></article>
<aside class="chat" aria-label="The chat beside it">The chat sits here, beside the page.</aside></div>
<script>window.__DATA={json.dumps(data)};window.__LISTS={json.dumps(LISTS)};window.__TRACKS={json.dumps(TRACKS)};</script>
<script>{FAKE}</script><script>{JS}</script>
<script>window.RouhMusic.shown();</script></body></html>"""
    out = HERE / name
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(page)
print("built", ", ".join(STATES))
