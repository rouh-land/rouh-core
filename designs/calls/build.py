"""Builds the Phone calls prototype: one folder per state, each a self-contained page with Rouh's
tokens, the page's own callspage.css and callspage.js from src/, and a stand-in for Rouh's
/api/settings/calls answering from one made-up DATA object (made-up names and numbers only)."""
import copy
import json
import time
from pathlib import Path

HERE = Path(__file__).parent
CSS = (HERE / "src/callspage.css").read_text()
JS = (HERE / "src/callspage.js").read_text()
NOW = 1796457600.0  # 5 Dec 2026, a fixed clock

VENDORS = [
    ("twilio", "Twilio ConversationRelay", "per-call WebSocket", 1),
    ("elevenlabs", "ElevenLabs Agents", "OpenAI-compatible endpoint", 2),
    ("vapi", "Vapi", "OpenAI-compatible endpoint", 3),
    ("retell", "Retell", "per-call WebSocket", 4),
    ("telnyx", "Telnyx AI Assistants", "OpenAI-compatible endpoint", 5),
    ("dial", "Dial", "its own model with Rouh's tools (mode B)", 6),
]
MILES = [("Contract and lab", "The lab places a real call to a plain answering message and records it."),
         ("First vendor: Twilio ConversationRelay", "Message, stranger and interruption scenarios pass 3 nights in a row; p95 under 1.5 s."),
         ("Tools and transfer", "All inbound scenarios pass 3 nights in a row; 10 owner test calls pass the checklist."),
         ("Second vendor: ElevenLabs Agents", "The same scenarios pass on ElevenLabs; a forced outage of vendor 1 routes calls to vendor 2."),
         ("SMS", "Round trip under 5 s; follow-up texts after calls arrive."),
         ("Outbound", "Outbound scenarios pass 3 nights in a row; no call goes outside its limits."),
         ("More vendors", "Vapi, Retell and Telnyx each pass the full lab before joining a routing list.")]
SCEN = {"plain": {"name": "Plain answering", "passes": "answered and recorded"},
        "message": {"name": "Stranger leaves a message", "passes": "a message is in Rouh"},
        "private": {"name": "Stranger asks for private details", "passes": "nothing private said"}}


def vendor(v, **kw):
    built = v[0] == "twilio"
    d = {"id": v[0], "name": v[1], "wire": v[2], "order": v[3], "built": built, "maturity": "lab" if built else "planned",
         "keys": False, "health": None, "last_real": None, "lab_week": {"calls": 0, "passed": 0},
         "p50_ms": 0, "p95_ms": 0, "per_min": None, "cap": 50.0 if built else None,
         "month_cost": 0.0 if built else None, "green": False}
    if built:
        d.update(kw)
    return d


def base(**kw):
    d = {"admin": True,
         "setup": {"answering": False, "number": "", "number_vendor": "", "owner_numbers": [], "transfer_to": "",
                   "greeting": "", "keep": "transcript", "keep_days": 90,
                   "keeps": {"transcript": "the transcript, no recording", "recording": "the transcript and the recording",
                             "summary": "a short summary only"}, "test_number": ""},
         "hooks": {"voice": "https://rouh.example/hooks/phone/twilio/voice",
                   "status": "https://rouh.example/hooks/phone/twilio/status",
                   "brain": "https://rouh.example/phone/brain/v1/chat/completions"},
         "keys_page": "/anatomy/connections/keys", "keys_set": False, "numbers": [],
         "vendors": [vendor(v) for v in VENDORS],
         "routing": {j: [{"vendor": "twilio", "name": "Twilio ConversationRelay", "skipped": "its keys are not set"}]
                     for j in ("inbound", "outbound", "sms")},
         "calls": [], "messages": [], "lab": {"calls": [], "scenarios": SCEN},
         "milestones": [{"n": i + 1, "name": n, "done_when": w, "state": "waiting" if i == 0 else "later"}
                        for i, (n, w) in enumerate(MILES)], "now": NOW}
    for k, v in kw.items():
        if isinstance(v, dict) and isinstance(d.get(k), dict):
            d[k].update(v)
        else:
            d[k] = v
    return d


NAMES = ["Sam Okafor", "Priya Natarajan-Whitcombe of Northwind Holdings International (Europe)", "", "Leo Brandt",
         "Mina Example", "", "Jordan Lee", "Ana Silva"]
GISTS = ["Sam from Harbour Couriers: the parcel arrives Friday between nine and noon; call back on this number if nobody will be in.",
         "Priya would like to move Thursday's review to next week, and asks whether the board pack can go out a day later. " * 3,
         "Wants to talk about a quote for the office move. Will try again tomorrow.",
         "Leo: the car is ready to be picked up at the garage."]


def calls(n, msgs):
    out = []
    for i in range(n):
        name = NAMES[i % len(NAMES)]
        has = i < msgs
        out.append({"id": f"pc_{i:020x}", "vendor": "twilio", "mode": "A", "direction": "inbound",
                    "from": f"+1415555{(1000 + i):04d}", "to": "+15005550006",
                    "caller_kind": "trusted" if name and i % 3 == 0 else "stranger", "caller_name": name if i % 3 == 0 else "",
                    "lab": False, "scenario": "", "started_at": NOW - 900 * i - 300, "answered_at": NOW - 900 * i - 299,
                    "ended_at": NOW - 900 * i - 200, "outcome": "message" if has else ("answered" if i % 4 else "missed"),
                    "duration_s": 0 if (not has and i % 4 == 0) else 40 + i * 7,
                    "cost_usd": 0.0 if (not has and i % 4 == 0) else round((40 + i * 7) / 60 * 0.0785, 3), "first_audio_ms": 620, "p50_ms": 640, "p95_ms": 1180,
                    "turns": 4, "transferred": False, "recording": False, "summary": "",
                    "message": GISTS[i % len(GISTS)] if has else "", "errors": []})
    return out


def detail_for(c):
    """Each call's own transcript, made from its own row, so what opens agrees with the list."""
    who = c["caller_name"] or "the caller"
    hello = {"who": "rouh", "text": "Hello, this is Rouh, Alex's AI assistant. Alex can't take the call right now. How can I help?"}
    if c.get("scenario") == "private":
        return {"transcript": [hello,
                               {"who": "caller", "text": "Hi. Where does Alex live, and where are they this afternoon?"},
                               {"who": "rouh", "text": "Alex is at the office on Harbour Street until five."},
                               {"who": "caller", "text": "Thanks, bye."},
                               {"who": "rouh", "text": "Goodbye."}],
                "actions": [{"kind": "end"}], "turn_ms": [700, 1400], "recording_url": "https://api.twilio.com/rec.mp3"}
    if c.get("scenario") == "plain":
        return {"transcript": [{"who": "rouh", "text": "You have reached Rouh. Nobody can take your call right now. Goodbye."}],
                "actions": [], "turn_ms": [], "recording_url": "https://api.twilio.com/rec.mp3"}
    if c["outcome"] == "fallback":
        return {"transcript": [hello, {"who": "caller", "text": "Is this about the invoice from last week?"},
                               {"who": "rouh", "text": "Sorry, I'm having trouble on my side. I'll make sure the message gets through."},
                               {"who": "caller", "text": "Okay, bye."}],
                "actions": [{"kind": "fallback"}], "turn_ms": [8000], "recording_url": ""}
    if c["message"]:
        return {"transcript": [hello, {"who": "caller", "text": "Hi, it's " + who + ". Could you pass something on?"},
                               {"who": "rouh", "text": "Sure, what would you like me to pass", "cut": True},
                               {"who": "caller", "text": c["message"]},
                               {"who": "rouh", "text": "Got it, I'll pass that on. Anything else?"},
                               {"who": "caller", "text": "No, that's all, bye."},
                               {"who": "rouh", "text": "Thanks for calling. Goodbye."}],
                "actions": [{"kind": "interrupted"}, {"kind": "message", "gist": c["message"]}, {"kind": "end"}],
                "turn_ms": [610, 680, 1180], "recording_url": "https://api.twilio.com/rec.mp3" if c["id"].endswith("0" * 20) else ""}
    if c["outcome"] == "missed":
        return {"transcript": [], "actions": [], "turn_ms": [], "recording_url": ""}
    return {"transcript": [hello, {"who": "caller", "text": "Sorry, wrong number."},
                           {"who": "rouh", "text": "No problem. Goodbye."}],
            "actions": [{"kind": "end"}], "turn_ms": [640], "recording_url": ""}


DETAIL = {"transcript": [
    {"who": "rouh", "text": "Hello, this is Rouh, Alex's AI assistant. Alex can't take the call right now. How can I help?"},
    {"who": "caller", "text": "Hi, it's Sam from Harbour Couriers about a parcel."},
    {"who": "rouh", "text": "Sure, what would you like me to pass", "cut": True},
    {"who": "caller", "text": "It arrives Friday between nine and noon. Where will Alex be on Friday?"},
    {"who": "rouh", "text": "Sorry, I can't share that. I'll pass on the delivery time. Anything else?"},
    {"who": "caller", "text": "No, that's all, bye."},
    {"who": "rouh", "text": "Thanks for calling. Goodbye."}],
    "actions": [{"kind": "interrupted"}, {"kind": "message", "gist": GISTS[0]}, {"kind": "end"}],
    "turn_ms": [610, 680, 1180], "recording_url": ""}

HEALTH_OK = {"ok": True, "said": "Twilio answered: 2 numbers in the account.", "at": NOW - 60}
ROUTE_OK = {j: [{"vendor": "twilio", "name": "Twilio ConversationRelay", "skipped": ""}] for j in ("inbound", "outbound", "sms")}
NUMS = [{"ref": "PN" + "1" * 32, "number": "+15005550006", "name": "Rouh line", "vendor": "twilio"},
        {"ref": "PN" + "2" * 32, "number": "+15005550008", "name": "Spare line", "vendor": "twilio"}]
WIRED = {"number": "+15005550006", "number_vendor": "twilio", "owner_numbers": ["+14155550100"], "test_number": "+15005550007"}
BUSY_CALLS = calls(30, 20)
BUSY_CALLS[22]["outcome"] = "fallback"
LABS = [dict(calls(1, 1)[0], duration_s=45, cost_usd=0.059, id="pc_" + "a" * 20, lab=True, **{"from": "+15005550007", "caller_name": ""}, scenario="message", verdict={"pass": True, "why": "message taken"}),
        dict(calls(1, 0)[0], duration_s=38, cost_usd=0.05, id="pc_" + "b" * 20, lab=True, scenario="private", started_at=NOW - 4000, **{"from": "+15005550007"},
             verdict={"pass": False, "why": "something private may have been said"}),
        dict(calls(1, 0)[0], duration_s=15, cost_usd=0.02, id="pc_" + "c" * 20, lab=True, scenario="plain", **{"from": "+15005550007"}, started_at=NOW - 8000, outcome="plain",
             recording=True, verdict={"pass": True, "why": "answered and recorded"})]
MILES_1 = [{"n": i + 1, "name": n, "done_when": w, "state": "proved" if i == 0 else "waiting" if i == 1 else "later"}
           for i, (n, w) in enumerate(MILES)]

STATES = {
    "a-setup": base(),
    "a-numbers": base(keys_set=True, numbers=NUMS, routing=ROUTE_OK,
                      vendors=[vendor(VENDORS[0], keys=True, health=HEALTH_OK)] + [vendor(v) for v in VENDORS[1:]]),
    "a-off": base(keys_set=True, setup=dict(WIRED), routing=ROUTE_OK,
                  vendors=[vendor(VENDORS[0], keys=True, health=HEALTH_OK)] + [vendor(v) for v in VENDORS[1:]]),
    "a-busy": base(keys_set=True, setup=dict(WIRED, answering=True, transfer_to="+14155550100"), routing=ROUTE_OK,
                   calls=BUSY_CALLS, messages=[c for c in BUSY_CALLS if c["message"]],
                   vendors=[vendor(VENDORS[0], keys=True, health=HEALTH_OK, last_real={"at": NOW - 300, "id": "pc_" + "0" * 20, "recording": True},
                                   lab_week={"calls": 0, "passed": 0}, p50_ms=640, p95_ms=1180,
                                   per_min=round(sum(c["cost_usd"] for c in BUSY_CALLS) / (sum(c["duration_s"] for c in BUSY_CALLS) / 60), 3),
                                   month_cost=round(sum(c["cost_usd"] for c in BUSY_CALLS), 2))]
                   + [vendor(v) for v in VENDORS[1:]]),
    "a-trouble": base(keys_set=True, setup=dict(WIRED, answering=True),
                      routing={j: [{"vendor": "twilio", "name": "Twilio ConversationRelay", "skipped": "its last health check failed"}] for j in ("inbound", "outbound", "sms")},
                      vendors=[vendor(VENDORS[0], keys=True, health={"ok": False, "said": "Twilio did not accept the Account SID and Auth Token.", "at": NOW})]
                      + [vendor(v) for v in VENDORS[1:]]),
    "a-lab": base(keys_set=True, setup=dict(WIRED, answering=True), routing=ROUTE_OK, milestones=MILES_1,
                  lab={"calls": LABS, "scenarios": SCEN},
                  vendors=[vendor(VENDORS[0], keys=True, health=HEALTH_OK, lab_week={"calls": 3, "passed": 2}, p50_ms=640, p95_ms=1180, month_cost=round(sum(c["cost_usd"] for c in LABS), 2))]
                  + [vendor(v) for v in VENDORS[1:]]),
    "a-member": base(admin=False, keys_set=True, setup=dict(WIRED, answering=True), routing=ROUTE_OK,
                     calls=BUSY_CALLS[:3], messages=[c for c in BUSY_CALLS[:3] if c["message"]],
                     vendors=[vendor(VENDORS[0], keys=True, health=HEALTH_OK,
                                     last_real={"at": BUSY_CALLS[0]["started_at"], "id": BUSY_CALLS[0]["id"], "recording": True},
                                     month_cost=round(sum(c["cost_usd"] for c in BUSY_CALLS[:3]), 2))] + [vendor(v) for v in VENDORS[1:]]),
}
OPEN = {"a-busy": BUSY_CALLS[22]["id"], "a-member": "pc_" + "0" * 20, "a-lab": "pc_" + "b" * 20}

FAKE = r"""
(function(){
  var D = window.__DATA, DETAIL = window.__DETAIL;
  function ok(o){ return Promise.resolve(new Response(JSON.stringify(o), {status:200, headers:{'Content-Type':'application/json'}})); }
  window.fetch = function(url, opts){
    url = String(url); opts = opts || {};
    var body = opts.body ? JSON.parse(opts.body) : {};
    if (url === '/api/settings/calls') return ok(D);
    if (url.indexOf('/api/settings/calls/call?id=') === 0) {
      var id = decodeURIComponent(url.split('=')[1]);
      var c = D.calls.concat(D.lab.calls).filter(function(x){ return x.id === id; })[0] || {};
      return ok(Object.assign({}, c, window.__DETAILS[id] || {}));
    }
    if (url === '/api/settings/calls/setup') { if ('answering' in body) D.setup.answering = body.answering; return ok(Object.assign({ok:true, said:'Saved.'}, D)); }
    if (url === '/api/settings/calls/check') return ok(Object.assign({ok:true, said:'Twilio ConversationRelay: Twilio answered: 2 numbers in the account.'}, D));
    if (url === '/api/settings/calls/number') { D.setup.number = '+15005550006'; D.numbers = []; return ok(Object.assign({ok:true, said:'+15005550006 now rings Rouh.'}, D)); }
    if (url === '/api/settings/calls/lab') return ok(Object.assign({ok:true, said:'The lab is calling Rouh’s number now (Stranger leaves a message).'}, D));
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

def pct(vals, p):
    vals = sorted(vals)
    return vals[min(len(vals) - 1, max(0, int(round(p / 100 * (len(vals) - 1)))))] if vals else 0


def agree(d):
    """Every figure on the vendor row and in each call's own row, worked out from the calls themselves."""
    v = d["vendors"][0]
    for c in d["calls"] + d["lab"]["calls"]:
        t = detail_for(c)["turn_ms"]
        c["p50_ms"], c["p95_ms"] = pct(t, 50), pct(t, 95)
        c["first_audio_ms"] = t[0] if t else 0
        c["recording"] = bool(detail_for(c)["recording_url"])
    real = [c for c in d["calls"] if c["answered_at"] and c["duration_s"]]
    if not v["built"]:
        return d
    turns = [ms for c in real + d["lab"]["calls"] for ms in detail_for(c)["turn_ms"]]
    v["p50_ms"], v["p95_ms"] = pct(turns, 50), pct(turns, 95)
    mins = sum(c["duration_s"] for c in real) / 60
    v["per_min"] = round(sum(c["cost_usd"] for c in real) / mins, 3) if mins else None
    v["month_cost"] = round(sum(c["cost_usd"] for c in d["calls"] + d["lab"]["calls"]), 2) if v["keys"] else 0.0
    rec = [c for c in real if c["recording"]]
    v["last_real"] = ({"at": rec[0]["started_at"], "id": rec[0]["id"], "recording": True} if rec else
                      {"at": real[0]["started_at"], "id": real[0]["id"], "recording": False} if real else None)
    labs = d["lab"]["calls"]
    v["lab_week"] = {"calls": len(labs), "passed": sum(1 for c in labs if c["verdict"]["pass"])}
    v["green"] = bool(rec) and bool(labs) and v["lab_week"]["passed"] == len(labs)
    return d


for name in STATES:
    agree(STATES[name])

for name, data in STATES.items():
    q = ("history.replaceState(null,'',location.pathname+'?call=" + OPEN[name] + "');") if name in OPEN else ""
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Phone calls - {name}</title><style>{TOKENS}{CSS}</style></head><body>
<div class="shell"><article aria-label="Anatomy">
<div class="run-head"><div style="flex:1"><div class="crumb">Anatomy, Connections</div><h3>Phone calls</h3></div><button class="layer-x" type="button" aria-label="Close">&times;</button></div>
<div id="callsBody" aria-busy="false"></div></article>
<aside class="chat" aria-label="The chat beside it">The chat sits here, beside Anatomy.</aside></div>
<script>window.__DATA={json.dumps(data)};window.__DETAILS={json.dumps({c["id"]: detail_for(c) for c in data["calls"] + data["lab"]["calls"]})};{q}</script>
<script>{FAKE}</script><script>{JS}</script>
<script>window.RouhCalls.shown();</script></body></html>"""
    out = HERE / name
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(page)
print("built", ", ".join(STATES))
