"""Builds the Microsoft Teams prototype: one folder per state, each a self-contained page with
Rouh's tokens, the page's own teamspage.css and teamspage.js from src/, and a stand-in for Rouh's
/api/settings/teams answering from one made-up DATA object (made-up names only)."""
import copy
import json
from pathlib import Path

HERE = Path(__file__).parent
CSS = (HERE / "src/teamspage.css").read_text()
JS = (HERE / "src/teamspage.js").read_text()

PERMS = [
    {"scope": "User.Read", "what": "who you are", "admin": False},
    {"scope": "offline_access", "what": "stay signed in", "admin": False},
    {"scope": "Team.ReadBasic.All", "what": "list your teams", "admin": False},
    {"scope": "Channel.ReadBasic.All", "what": "list their channels", "admin": False},
    {"scope": "ChannelMessage.Read.All", "what": "read and search channel messages", "admin": True},
    {"scope": "ChannelMessage.Send", "what": "post in a channel, on your yes", "admin": False},
    {"scope": "Chat.Read", "what": "read your chats", "admin": False},
    {"scope": "ChatMessage.Send", "what": "send in a chat, on your yes", "admin": False},
]
CB = "https://rouh.example/auth/teams/callback"
APP = {"client_id": "3f2a9c1e-5b7d-4e8a-9c21-6d0f4b8a7e13", "tenant_id": "8b1d4c2a-0e6f-4a3b-b5c7-1f9e2d8a6c40",
       "secret_last4": "Q~7x", "ready": True}
BASE = {"admin": True, "callback": CB, "permissions": PERMS, "app": None, "connected": False,
        "consent_url": "", "missing": []}
CONSENT = ("https://login.microsoftonline.com/8b1d4c2a-0e6f-4a3b-b5c7-1f9e2d8a6c40/adminconsent?client_id="
           "3f2a9c1e-5b7d-4e8a-9c21-6d0f4b8a7e13&redirect_uri=https%3A%2F%2Frouh.example%2Fauth%2Fteams%2Fcallback")
CONN = {"connected": True, "app": APP, "consent_url": CONSENT,
        "account": {"name": "Alexandra Example-Whitfield", "email": "alexandra.example-whitfield@northwind-holdings-international.example",
                    "org": "Northwind Holdings International (Europe and Middle East)"},
        "since": "5 Dec 2026, 09:12", "reached": "5 Dec 2026, 09:40",
        "reach": {"teams": 4, "channels": 31, "chats": 23}}

def st(**kw):
    d = copy.deepcopy(BASE); d.update(copy.deepcopy(kw)); return d

STATES = {
    "a-setup": st(),
    "a-member": st(admin=False),
    "a-ready": st(app=APP, consent_url=CONSENT),
    "a-connected": st(**CONN),
    "a-consent": st(**dict(CONN, reach={"teams": 4, "channels": 31, "chats": 23},
                           missing=[{"scope": "ChannelMessage.Read.All", "why": "read or search channel messages"}])),
    "a-lapsed": st(app=APP, consent_url=CONSENT, lapsed=True, account=CONN["account"], since=CONN["since"], reached=CONN["reached"],
                   lapsed_said="Microsoft would no longer renew Rouh's sign-in (the client secret may have expired)."),
    "a-error": st(app=APP, consent_url=CONSENT),
}
RETURN = {"a-error": "?teams=error&say=" + "Microsoft refused the sign-in: the redirect URI does not match the one registered for the app (AADSTS50011).".replace(" ", "%20")}

FAKE = r"""
(function(){
  var D = window.__DATA;
  function ok(o){ return Promise.resolve(new Response(JSON.stringify(o), {status:200, headers:{'Content-Type':'application/json'}})); }
  window.fetch = function(url, opts){
    url = String(url); opts = opts || {};
    var body = opts.body ? JSON.parse(opts.body) : {};
    if (url === '/api/settings/teams' && (!opts.method || opts.method === 'GET')) return ok(D);
    if (url === '/api/settings/teams/app') { D.app = {client_id: body.client_id, tenant_id: body.tenant_id, secret_last4: String(body.client_secret||'').slice(-4), ready: true};
      return ok(Object.assign({ok:true, said:'Saved. Now press Connect to sign in to your Microsoft account.'}, D)); }
    if (url === '/api/settings/teams/app/remove') { D.app = null; return ok(Object.assign({ok:true, said:'Rouh has forgotten the Microsoft app.'}, D)); }
    if (url === '/api/settings/teams/check') { D.reached = '5 Dec 2026, 10:02'; } if (url === '/api/settings/teams/check') return ok(Object.assign({ok:true, said:'Microsoft Teams answered just now: 4 teams, 31 channels and 23 chats.'}, D));
    if (url === '/api/settings/teams/disconnect') { D.connected = false; D.lapsed = false; return ok(Object.assign({ok:true, said:'Rouh has forgotten your Microsoft sign-in.'}, D)); }
    return ok({});
  };
})();
"""

TOKENS = """
:root { color-scheme: dark; --bg:#0a0c10; --panel:#12161c; --panel-2:#161b22; --line:#232a34; --line-soft:#1b2129; --text:#e7ecf3;
  --dim:#8d9aac; --dimmer:#64707f; --accent:#5ec2ff; --accent-ink:#04121c; --accent-soft:rgba(94,194,255,.14);
  --good:#57d9a3; --warn:#f2b45e; --bad:#ff7a70; --focus:#ffd76a; --radius:14px; --radius-s:9px;
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace;
  --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
@media (prefers-color-scheme: light) { :root { color-scheme: light; --bg:#f6f7f9; --panel:#ffffff; --panel-2:#f0f2f5; --line:#d6dbe2;
  --line-soft:#e4e8ed; --text:#141a22; --dim:#4f5b6b; --dimmer:#6b7686; --accent:#0a6fb0; --accent-ink:#ffffff;
  --accent-soft:rgba(10,111,176,.10); --good:#13795b; --warn:#9a5b00; --bad:#b3261e; --focus:#8a5a00; } }
html, body { margin:0; background:var(--bg); color:var(--text); font-family:var(--sans); font-size:15px; }
.shell { display:grid; grid-template-columns: minmax(0,1fr) 520px; min-height:100vh; }
.chat { border-left:1px solid var(--line); background:var(--panel); padding:16px; color:var(--dim); font-size:13px; }
@media (max-width: 1100px) { .shell { grid-template-columns: minmax(0,1fr); } .chat { display:none; } }
article { display:flex; flex-direction:column; padding:16px 20px; min-height:100vh; box-sizing:border-box; min-width:0; }
.run-head { display:flex; align-items:center; gap:12px; margin-bottom:16px; }
.run-head h3 { margin:0; font-size:18px; flex:1; }
.crumb { color:var(--dim); font-size:13px; }
.layer-x { width:44px; height:44px; border-radius:999px; border:1px solid var(--line); background:transparent; color:var(--text); font-size:22px; cursor:pointer; }
@media (max-width: 640px) { article { padding:12px 16px; } }
"""

for name, data in STATES.items():
    ret = RETURN.get(name, "")
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Microsoft Teams - {name}</title><style>{TOKENS}{CSS}</style></head><body>
<div class="shell"><article aria-label="Anatomy">
<div class="run-head"><div style="flex:1"><div class="crumb">Anatomy, Connections</div><h3>Microsoft Teams</h3></div><button class="layer-x" type="button" aria-label="Close">&times;</button></div>
<div id="teamsBody" aria-busy="false"></div></article>
<aside class="chat" aria-label="The chat beside it">The chat sits here, beside Anatomy.</aside></div>
<script>window.__DATA={json.dumps(data)};{"history.replaceState(null,'',location.pathname+" + json.dumps(ret) + ");" if ret else ""}</script>
<script>{FAKE}</script><script>{JS}</script>
<script>window.RouhTeams.shown();</script></body></html>"""
    out = HERE / name
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(page)
print("built", ", ".join(STATES))
