# A stand-in for the person: writes into the real Rouh what a person's setup and a chat leave there. ROUH_CHECK_MODE says how the answer goes.
param([int]$A, [int]$B)
$mode = $env:ROUH_CHECK_MODE; $sum = $A + $B; $env:WSL_UTF8 = '1'
function Do-It([string]$py) {
  $b = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($py -replace "`r", '')))
  $c = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("echo $b | base64 -d | docker compose -p rouh -f ~/rouh/stack/stack.json exec -T --user 10001:10001 core python manage.py shell"))
  wsl.exe -d Rouh -u rouh --cd '~' --exec sh -lc "echo $c | base64 -d | sh" 2>&1 | Out-File -Append -Encoding utf8 D:\person.txt
}
$ErrorActionPreference = 'Continue'
Do-It @"
import secrets, time
from django.core.management import call_command
from rouh.web import firstrun
call_command("setup", username="test+windows@rouh.land", email="test+windows@rouh.land", first_name="Test", last_name="Windows", password=secrets.token_urlsafe(32), zone="Europe/Sofia", no_migrate=True, verbosity=0)
u = firstrun.the_owner(); firstrun._save(u, made_at=time.time(), connected=True, chose_at=time.time())
print("owner", u.pk)
"@
Start-Sleep 8
Do-It @"
import time
from rouh.models import RouhBirth
from rouh.web import firstrun
u = firstrun.the_owner(); t = time.time()
RouhBirth.objects.create(org_id=str(u.org_id), name="Stand In", tag="x", born_at=t, birth_key="standin", daily_public="x", daily_private="x", daily_since=t, recovery_public="x")
firstrun._save(u, named_at=t); print("born")
"@
Start-Sleep 25
Do-It @"
import time
from rouh import providerkeys
from rouh.web import firstrun
u = firstrun.the_owner()
providerkeys.save(str(u.org_id), "anthropic", "sk-ant-api03-this-is-a-stand-in-and-no-key-at-all", by="stand-in")
firstrun._save(u, keys={"anthropic": {"state": "ok", "last4": "tall", "at": time.time()}}, done_at=time.time()); print("key", firstrun.key_states(u))
"@
if ($mode -eq 'silent') { exit }
Start-Sleep 8
Do-It @"
import json, time
from rouh.models import TranscriptMessage as M, Spend
mode, chat, t = "$mode", "chat-standin", time.time()
q = M.objects.create(session_id=chat, ts=t, role="user", content=json.dumps([{"type": "text", "text": "What is $A plus $B? Answer with only the number."}]))
M.objects.filter(id=q.id).update(root=q.id)
said = {"real": "$sum", "canned": "$sum", "error": "**Claude Code stopped:** Credit balance is too low", "nothing": ""}[mode]
if said: M.objects.create(session_id=chat, ts=t + 1, role="assistant", content=json.dumps([{"type": "text", "text": said}]), root=q.id)
if mode == "real": Spend.objects.create(ts=t + 1, session_id=chat, model="claude-haiku-4-5", input_tokens=9, output_tokens=5, cost=0.0001)
print("asked", q.id, mode)
"@
