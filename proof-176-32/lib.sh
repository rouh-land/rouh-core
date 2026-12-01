# Shared helpers for the proof workflow. Task 176, step 176-32.
C() { sg docker -c "docker compose -p rouh -f $HOME/rouh/stack/stack.json --env-file $HOME/rouh/.env --env-file $HOME/rouh/stack/release.env $*"; }
R() { sg docker -c "rouh $*"; }
# answers NAME: how many seconds until the Rouh's own address answers over https from outside (here,
# through rouh.page's public relay), up to 300 s; prints the HTTP status of /healthz and of /.
answers() {
  local what="$1" t0=$(date +%s) code=000
  for i in $(seq 1 150); do
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 8 "https://$HOST/healthz" || true)
    [ "$code" = 200 ] && break
    sleep 2
  done
  local took=$(( $(date +%s) - t0 ))
  local root=$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' --max-time 8 "https://$HOST/" || true)
  local sha=$(curl -s --max-time 8 "https://$HOST/healthz" | python3 -c 'import json,sys
try: d=json.load(sys.stdin); print((d.get("git") or {}).get("sha","")[:10], d.get("build",""))
except Exception: print("-")' )
  echo "$(date -u +%H:%M:%S) $what: https://$HOST/healthz $code after ${took}s; / $root; code $sha" | tee -a "$OUT/address.txt"
  live "$what"
  [ "$code" = 200 ]
}
# live PHASE: tell the job outside the address and the phase, so it checks from its own network too.
live() {
  ( d=$(mktemp -d); cd "$d"; printf '%s\n%s\n%s\n' "$HOST" "$1" "$(date -u +%s)" > status.txt
    git init -q -b live && git add -A && git -c user.name=proof -c user.email=proof@rouh.invalid commit -qm "$1"
    git push -qf "https://x-access-token:$GH_TOKEN@github.com/$GITHUB_REPOSITORY" "live:refs/heads/$LIVE_BRANCH" ) || true
}
# hold SECONDS: wait for the job outside to check, or until SECONDS pass.
hold() { sleep "$1"; }
