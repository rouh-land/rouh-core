#!/bin/bash
# The Mac release check (task 176): what a real Mac proves before a release is trusted to strangers,
# from the download to Rouh's first reply. A person runs it by hand, in Terminal, not with sudo:
#
#   curl -fsSL https://raw.githubusercontent.com/rouh-land/rouh-core/main/deploy/mac/release-check/mac-release-check.sh -o /tmp/rouh-check.sh && bash /tmp/rouh-check.sh
#
# The person sets Rouh up in the app, as anybody would; this watches, times and checks each step from
# outside, then takes all of it off again. It leaves one text file in the home folder,
# rouh-mac-check.txt, with names, addresses and keys taken out. The same line with --undo at its end
# removes everything after a run that was cut off. README.md beside it has the whole list.
#
# Never on a Mac with a Rouh: it stops before changing anything when there is one, or any trace of one,
# for the Mac's start item, its port and /Applications are shared by everybody on that Mac. What it
# removes is only what was not there when it began (written down in $MINE/before).
#
#   --undo      only take off what a cut-off run left     --keep   leave Rouh on this Mac at the end
#   --minutes N how long to wait for the first reply (90)
#   --self-test answers|reply  on GitHub's Macs: asks nothing, stops there and takes everything off, once
#                 the file in ROUH_CHECK_HOLD, if any, is gone (tests/install/mac_install.py does the person's part)
# Written for macOS's own bash 3.2.
set -u
export LC_ALL=en_US.UTF-8
PATH="/usr/bin:/bin:/usr/sbin:/sbin"

UNDO=; KEEP=; MINUTES=90; STOP_AT=
while [ $# -gt 0 ]; do
  case "$1" in
    --undo) UNDO=1 ;;
    --keep) KEEP=1 ;;
    --minutes) MINUTES="${2:-90}"; shift ;;
    --self-test) STOP_AT="${2:-}"; shift ;;
    *) echo "Unknown: $1"; exit 64 ;;
  esac
  shift
done

APP="/Applications/Rouh for Mac.app"
ID=it.rouh.mac
PLIST="/Library/LaunchDaemons/$ID.hostd.plist"
LIB="$HOME/Library"
SUP="$LIB/Application Support/Rouh"
MINE="$LIB/Application Support/RouhCheck"
COLIMA="$HOME/.colima"
RESULT="$HOME/rouh-mac-check.txt"
AGENT='Mozilla/5.0 (compatible; RouhInstallTestBot/1.0; +https://rouh.land/)'
#: The app's own files, all of them absent on a Mac that never had it.
OWN=("$SUP" "$LIB/Logs/Rouh" "$LIB/Preferences/$ID.plist" "$LIB/Caches/$ID" "$LIB/HTTPStorages/$ID"
     "$LIB/HTTPStorages/$ID.binarycookies" "$LIB/WebKit/$ID" "$LIB/Saved Application State/$ID.savedState")
#: Colima's folders for Rouh's machine (LinuxWipe.colimaFolders in rouh-mac).
MACHINE=("$COLIMA/rouh" "$COLIMA/_lima/colima-rouh" "$COLIMA/_lima/_disks/colima-rouh" "$COLIMA/_store/colima-rouh.json")
#: Download caches a Colima of the person's own would share: only what is new in them goes.
CACHES=("$LIB/Caches/colima" "$LIB/Caches/lima")

[ "$(uname -s)" = Darwin ] || { echo "This check is for a Mac."; exit 2; }
[ "$(id -u)" != 0 ] || { echo "Run it as yourself, without sudo."; exit 2; }
umask 077
LOG="$(mktemp -t rouh-check)"
RESULTS=; PASSED=0; FAILED=0; SKIPPED=0

# --- saying it, without the person's names, addresses or keys ---------------------------------------
clean() {
  FULL="$(id -F 2>/dev/null)" ME="$(id -un)" HOST="$(scutil --get ComputerName 2>/dev/null)" \
  LHOST="$(scutil --get LocalHostName 2>/dev/null)" HN="$(hostname -s 2>/dev/null)" perl -pe '
    BEGIN { my %s; for my $v (@ENV{qw(FULL HOST LHOST HN ME)}) { next unless defined $v; $s{$v} = 1; $s{$_} = 1 for split /[\s]+/, $v }
      @names = map { quotemeta } grep { length > 2 && !/^(mac|macbook|pro|air|mini|imac|studio|the|and)$/i } sort { length $b <=> length $a } keys %s;
      $names = join "|", @names; }
    s/\bsk-[A-Za-z0-9_\-]{8,}/[key]/g;
    s/\b(gh[pousr]_|github_pat_|xai-|AIza)[A-Za-z0-9_\-]{12,}/[key]/g;
    s/\b(basic|bearer)\s+[A-Za-z0-9+\/=._\-]{12,}/${1} [key]/gi;
    s/\b([A-Z0-9_]*(?:PASSWORD|PASSWD|SECRET|TOKEN|API_KEY|_KEY|_PASS|INSTALL_CODE)[A-Z0-9_]*)\s*([=:])\s*\S+/${1}${2}[key]/gi;
    s/([?&](?:code|token|key|pass|pair)=)[^&\s"]+/$1.../gi;
    s/[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+/[email]/g;
    s/\b[a-z0-9\-]+\.rouh\.(is|page)\b/[address]/gi;
    s/\b(?!127\.|0\.0\.0\.0)\d{1,3}(?:\.\d{1,3}){3}\b/[ip]/g;
    s/$names/[name]/gi if length $names;'
}
log() { printf '%s\n' "$*" | clean >> "$LOG"; }
note() { local t; t="$(date +%H:%M:%S) $*"; printf '%s\n' "$t"; log "$t"; }
bold() { printf '\n\033[1m%s\033[0m\n' "$*"; log "$*"; }
mark() { RESULTS="$RESULTS$1=$2
"; }
pass() { PASSED=$((PASSED + 1)); mark "$1" "pass${2:+ ($2)}"; note "PASS $1${2:+, $2}"; }
fail() { FAILED=$((FAILED + 1)); mark "$1" "FAIL: $2"; note "FAIL $1: $2"; }
skip() { SKIPPED=$((SKIPPED + 1)); mark "$1" "skipped: $2"; note "SKIP $1: $2"; }
check() { # check ID WHY COMMAND...
  local id="$1" why="$2"; shift 2
  if "$@" >> "$LOG.raw" 2>&1; then pass "$id"; else fail "$id" "$why"; fi
}
refuse() { printf '\nNot started, and nothing was changed: %s\n' "$*"; rm -f "$LOG" "$LOG.raw"; exit 2; }
ask() { [ -z "$STOP_AT" ] || return 0; local a; read -r -p "$1 [y/N] " a < /dev/tty; case "$a" in y|Y|yes|Yes) return 0 ;; esac; return 1; }
# A word, not a key: a Return pressed while waiting must never be the yes that deletes.
word() { [ -z "$STOP_AT" ] || return 0; local a; while :; do read -r -p "$1 Type $2: " a < /dev/tty || return 1; [ "$a" = "$2" ] && return 0; [ -n "$a" ] && [ -n "${3:-}" ] && return 1; done; }
there() { [ -e "$1" ] || [ -L "$1" ]; }

# --- Rouh, from outside it ---------------------------------------------------------------------------
hostd() { "$APP/Contents/MacOS/rouh-hostd" "$@"; }
dock() { DOCKER_HOST="unix://$COLIMA/rouh/docker.sock" DOCKER_CONFIG="$SUP/docker" "$SUP/tools/bin/docker" "$@"; }
linux() { PATH="$SUP/tools/bin:$SUP/tools/lima/bin:$PATH" "$SUP/tools/bin/colima" ssh --profile rouh -- "$@"; }
core() { local c; c="$(dock ps -q --filter label=com.docker.compose.project=rouh --filter label=com.docker.compose.service=core 2>/dev/null | head -1)"
  [ -n "$c" ] || return 1; dock exec -i -w /code "$c" "$@"; }
port() { local p; p="$(sed -n 's/^ROUH_PORT=//p' "$SUP/stack/stack.env" 2>/dev/null | head -1)"; echo "${p:-8420}"; }
answers() { curl -fsS -m 8 -o /dev/null "http://127.0.0.1:$(port)/healthz" 2>/dev/null; }
wait_for() { local end=$(( $(date +%s) + $1 )); shift; while [ "$(date +%s)" -lt "$end" ]; do "$@" && return 0; sleep 3; done; return 1; }
# Past macOS's own "are you sure": the process is there while that is still asked, its settings are not.
running() { pgrep -xq RouhForMac && { [ -d "$SUP" ] || defaults read "$ID" >/dev/null 2>&1; }; }
put_away() { local v; hdiutil info | sed -n 's|.*\(/Volumes/Rouh for Mac.*\)|\1|p' | while IFS= read -r v; do hdiutil detach "$v" -force; done >/dev/null 2>&1; }
has_tools() { [ -x "$SUP/tools/bin/colima" ] && [ -x "$SUP/tools/bin/docker" ] && [ -x "$SUP/docker/cli-plugins/docker-compose" ]; }
has_machine() { [ -S "$COLIMA/rouh/docker.sock" ] && dock info >/dev/null 2>&1; }
starts_with_mac() { [ -f "$PLIST" ] && launchctl print "system/$ID.hostd" >/dev/null 2>&1; }
first_run() { core python manage.py first_run_state 2>/dev/null | tail -1; }
has_owner() { first_run | grep -q '"owner": true'; }
has_key() { first_run | grep -q '"done": true'; }
# Whether somebody wrote and Rouh answered after it. Rouh's own greeting is no answer: it follows a note of
# Rouh's software. One word comes back, never what was said.
talked() { core python manage.py shell -c '
from rouh.models import TranscriptMessage as M
asked = M.objects.filter(role="user", note=False).order_by("id").first()
got = asked and M.objects.filter(role="assistant", notice=False, session_id=asked.session_id, id__gt=asked.id).exists()
print("REPLY" if got else "ASKED" if asked else "NOTHING")' 2>/dev/null | tail -1; }
replied() { [ "$(talked)" = REPLY ]; }

# macOS's own reports of the app quitting unexpectedly since the check began: how many, and why.
crashes() { find "$LIB/Logs/DiagnosticReports" -name 'RouhForMac*.ips' -newer "$MINE/before" 2>/dev/null; }
crash_check() {
  local f n; n="$(crashes | grep -c .)"
  [ "$n" = 0 ] && { pass app.never-crashed; return; }
  fail app.never-crashed "the app quit unexpectedly $n times"
  crashes | head -2 | while IFS= read -r f; do
    log "--- why, from macOS's report"
    grep -E '"(exception|termination|asi|faultingThread|modelCode|symbol)"|"message"' "$f" | cut -c1-600 | head -50 | clean >> "$LOG"
  done
}

# --- what was here before ------------------------------------------------------------------------------
sleep_settings() { pmset -g custom 2>/dev/null | awk '/^[A-Z].*:$/ {p=$1} $1=="sleep"||$1=="autorestart" {print p, $1, $2}'; }
listing() { local d; for d in "${CACHES[@]}"; do [ -d "$d" ] && find "$d"; done; return 0; }
rouh_here() { # the first trace of a Rouh, in words
  local p
  there "$APP" && { echo "Rouh for Mac is in Applications"; return 0; }
  [ -e "$PLIST" ] && { echo "a Rouh starts with this Mac"; return 0; }
  for p in "${OWN[@]}" "${MACHINE[@]}"; do there "$p" && { echo "there is something of Rouh's in $p"; return 0; }; done
  defaults read "$ID" >/dev/null 2>&1 && { echo "Rouh for Mac has been used by this account"; return 0; }
  security find-generic-password -s land.rouh.companion >/dev/null 2>&1 && { echo "this Mac is paired with a Rouh"; return 0; }
  p="$(mdfind "kMDItemCFBundleIdentifier == '$ID'" 2>/dev/null | head -1)"
  [ -n "$p" ] && { echo "there is a copy of Rouh for Mac at $p"; return 0; }
  nc -z 127.0.0.1 8420 >/dev/null 2>&1 && { echo "another program uses port 8420, which Rouh needs"; return 0; }
  return 1
}

# --- taking it off -------------------------------------------------------------------------------------
# Only ever after $MINE/before says that none of it was here when the check began.
take_off() {
  local p left= new
  [ -f "$MINE/before" ] || return 1
  note "Taking Rouh off this Mac"
  # The app is ended first, without its question, so it starts nothing again; Rouh itself still runs,
  # because only it can tell rouh.land that it is gone and its address is free.
  pkill -x RouhForMac 2>/dev/null; sleep 2; pkill -9 -x RouhForMac 2>/dev/null
  put_away
  if [ -x "$APP/Contents/MacOS/rouh-hostd" ] && there "$SUP"; then
    hostd wipe-linux WIPE > "$LOG.wipe" 2>&1 && pass undo.rouh-erased || fail undo.rouh-erased "the app's own Erase everything did not finish"
    clean < "$LOG.wipe" | tail -12 >> "$LOG"
    grep -q "could not be told\|was not told" "$LOG.wipe" && note "rouh.land was not told. Remove this Rouh there, under Your Rouhs."
    rm -f "$LOG.wipe"
  fi
  if there "$PLIST" || there "$APP"; then
    [ -n "$STOP_AT" ] || echo "Your Mac's password, to take Rouh out of what starts with this Mac (nothing shows as you type):"
    sudo /bin/sh -c "/bin/launchctl bootout system/$ID.hostd 2>/dev/null; /bin/rm -f '$PLIST'" || note "The start item was not removed"
  fi
  # The Mac's sleep and power settings, when the app's Fix It for Me changed them.
  if [ "$(sleep_settings)" != "$(cat "$MINE/sleep" 2>/dev/null)" ]; then
    while read -r where key value; do
      case "$where" in AC) p=-c ;; Battery) p=-b ;; UPS) p=-u ;; *) continue ;; esac
      sudo pmset "$p" "$key" "$value"
    done < "$MINE/sleep"
    [ "$(sleep_settings)" = "$(cat "$MINE/sleep")" ] && pass undo.sleep-settings || fail undo.sleep-settings "compare System Settings, Battery or Energy, with before"
  fi
  tccutil reset All "$ID" >/dev/null 2>&1
  local machine_gone=1
  for p in "${MACHINE[@]}"; do there "$p" && machine_gone=; done
  if [ -z "$machine_gone" ]; then
    note "Rouh's Linux is still here, so nothing more was removed. Restart the Mac, then run the same line with --undo at its end."
    return 1
  fi
  pkill -f "$APP/" 2>/dev/null
  rm -rf "$APP" 2>/dev/null || sudo rm -rf "$APP"
  for p in "${OWN[@]}"; do rm -rf "$p"; done
  defaults delete "$ID" >/dev/null 2>&1; rm -f "$LIB/Preferences/$ID.plist"
  while security delete-generic-password -s land.rouh.companion >/dev/null 2>&1; do :; done
  # Colima's own folder and caches: whole when there were none, else only what is new.
  grep -qx "colima=no" "$MINE/before" && rm -rf "$COLIMA"
  listing | while IFS= read -r new; do grep -qxF "$new" "$MINE/caches" || { [ -d "$new" ] || rm -f "$new"; }; done
  for p in "${CACHES[@]}"; do [ -d "$p" ] && find "$p" -depth -type d -empty -exec rmdir {} \; 2>/dev/null; done
  # Looked at, not trusted.
  for p in "$APP" "$PLIST" "${OWN[@]}" "${MACHINE[@]}"; do there "$p" && left="$left $p"; done
  grep -qx "colima=no" "$MINE/before" && there "$COLIMA" && left="$left $COLIMA"
  launchctl print "system/$ID.hostd" >/dev/null 2>&1 && left="$left the-start-item"
  nc -z 127.0.0.1 8420 >/dev/null 2>&1 && left="$left port-8420"
  if [ -n "$left" ]; then fail undo.mac-as-before "still here:$left"; return 1; fi
  pass undo.mac-as-before
  rm -rf "$MINE"
}

finish() { # the one file to hand back
  local ok=yes; [ "$FAILED" = 0 ] || ok=no
  {
    echo "Rouh for Mac, hand check"
    echo "ok=$ok passed=$PASSED failed=$FAILED skipped=$SKIPPED"
    echo "at=$(date -u +%Y-%m-%dT%H:%M:%SZ) minutes=$(( ($(date +%s) - BEGAN) / 60 ))"
    echo "$FACTS"; echo; printf '%s' "$RESULTS"; echo; cat "$LOG"
  } | clean > "$RESULT"
  note "$PASSED passed, $FAILED failed, $SKIPPED skipped"
  rm -f "$LOG" "$LOG.raw"
  [ -n "$STOP_AT" ] || open -R "$RESULT"
  bold "Done. Drop this file into the chat: rouh-mac-check.txt, in your home folder (Finder shows it now)."
  [ "$ok" = yes ]
}

# --- before anything is changed ---------------------------------------------------------------------
BEGAN=$(date +%s); FACTS=
if [ -f "$MINE/before" ]; then
  if [ -n "$UNDO" ] || ask "A check on this Mac was cut off. Take off the Rouh it installed?"; then
    # Asked whenever a Rouh's machine is here, running or not: it may have been used for real since.
    if there "${MACHINE[0]}" || there "${MACHINE[1]}"; then
      echo "This deletes the Rouh on this Mac, with everything in it. If anybody has begun to use it, stop now."
      word "To delete it," ERASE stop || { echo "Nothing was removed."; exit 1; }
    fi
    take_off || exit 1
    echo "This Mac is as it was before that check."
    [ -z "$UNDO" ] || exit 0
  else exit 2; fi
elif [ -n "$UNDO" ]; then echo "There is nothing of a check to take off this Mac."; exit 0; fi

os="$(sw_vers -productVersion)"; [ "${os%%.*}" -ge 14 ] || refuse "Rouh needs macOS 14 or later, and this Mac has $os."
[ "$(sysctl -n kern.hv_support 2>/dev/null)" = 1 ] || refuse "this Mac cannot run Rouh's Linux. A Mac that is itself a virtual machine cannot."
mem=$(( $(sysctl -n hw.memsize) / 1073741824 )); [ "$mem" -ge 8 ] || refuse "Rouh needs 8 GB of memory, and this Mac has $mem."
free=$(( $(df -k "$HOME" | awk 'NR==2 {print $4}') / 1048576 )); [ "$free" -ge 40 ] || refuse "Rouh needs 40 GB of free disk, and this Mac has $free."
id -Gn | tr ' ' '\n' | grep -qx admin || refuse "it needs an account that may administer this Mac."
found="$(rouh_here)" && refuse "$found. This check removes what it installs, so it only runs on a Mac without Rouh. Use another Mac."
chip="$(uname -m)"; FACTS="macos=$os chip=$chip memory_gb=$mem free_gb=$free model=$(sysctl -n hw.model)"

bold "The Rouh for Mac check: about 40 minutes, with you there for about 20."
echo "  - you set Rouh up in the app, as a stranger would; this window watches, times and checks it"
echo "  - it reads none of your files, and takes Rouh off again at the end"
echo "  - you need: an email address with no rouh.land account yet, an Anthropic or OpenAI API key,"
echo "    and this Mac's password. Keep the Mac plugged in"
echo
ask "Start?" || refuse "you said no."
mkdir -p "$MINE"
HAD_DOCKER=; there "$HOME/.docker" && HAD_DOCKER=1
listing > "$MINE/caches"; sleep_settings > "$MINE/sleep"
{ there "$COLIMA" && echo colima=yes || echo colima=no; } > "$MINE/before"
caffeinate -dims -w $$ & AWAKE=$!
trap 'printf "\nCut off. Run the same line with --undo at its end to take Rouh off this Mac.\n"; rm -f "$LOG" "$LOG.raw"; exit 130' INT TERM

step() { # step ID SECONDS TEST...: waits, and says how long since the last one
  local id="$1" limit="$2" from; from=$(date +%s); shift 2
  if wait_for "$limit" "$@"; then pass "$id" "$(( $(date +%s) - from )) s"; return 0; fi
  fail "$id" "not after $((limit / 60)) minutes"; return 1
}
stop_here() { [ "$STOP_AT" = "$1" ]; }

watch_it() {
  local dmg="$MINE/Rouh for Mac.dmg" v
  # --- 1. the download, as rouh.land gives it to anybody ----------------------------------------------
  note "Downloading Rouh for Mac from rouh.land"
  if ! curl -fsSL -A "$AGENT" -o "$dmg" https://rouh.land/mac/download/latest; then fail download "rouh.land did not give the app"; return 1; fi
  pass download "$(( $(stat -f %z "$dmg") / 1000000 )) MB"
  # Marked as a browser marks it, so macOS asks what it asks of anybody.
  xattr -w com.apple.quarantine "0083;$(printf '%x' "$(date +%s)");Safari;" "$dmg"
  check download.apple-accepts "macOS does not accept the download as notarized" spctl -a -t open --context context:primary-signature "$dmg"
  open "$dmg"
  bold "1. In the window that opened, drag Rouh for Mac onto Applications. Then open it from Applications."
  echo "   macOS asks whether you are sure, because it is from the internet: press Open."
  echo "   If macOS ever says the app quit unexpectedly, press Reopen and go on: the file will say why."
  step app.in-applications 900 test -x "$APP/Contents/MacOS/RouhForMac" || return 1
  check app.apple-accepts "macOS does not accept the app as notarized" spctl -a "$APP"
  v="$(defaults read "$APP/Contents/Info" CFBundleShortVersionString 2>/dev/null)"; FACTS="$FACTS app=$v"
  step app.opens 600 running || return 1
  bold "2. In the app: Run Rouh on this Mac, then Set Up Rouh, and go on as it says."
  echo "   Choose a Connected Rouh, and type the email address you kept for this."
  echo "   The Mac asks for its password once. At the Claude plan you may press Go on without a plan."
  step setup.tools 900 has_tools || return 1
  put_away
  step setup.linux 1200 has_machine || return 1
  step setup.starts-with-mac 900 starts_with_mac || return 1
  step setup.rouh-answers 1500 answers || return 1
  note "Rouh answers on this Mac, $(( ($(date +%s) - BEGAN) / 60 )) minutes after the start"

  # --- 2. what is only true on a Mac -----------------------------------------------------------------
  if linux true >/dev/null 2>&1; then
    if [ -n "$(linux ls /Users 2>/dev/null)" ]; then fail walls.no-mac-files "Rouh's Linux can see this Mac's folders"; else pass walls.no-mac-files; fi
  else skip walls.no-mac-files "the Linux did not take a command"; fi
  if lsof -nP -iTCP:"$(port)" -sTCP:LISTEN 2>/dev/null | awk 'NR>1 {print $9}' | grep -qv '^127\.0\.0\.1:\|^\[::1\]:'; then
    fail walls.this-mac-only "Rouh's page listens beyond this Mac"
  else pass walls.this-mac-only; fi
  check release.known "the watcher does not know which release runs" sh -c "'$APP/Contents/MacOS/rouh-hostd' release | grep -q '^running: .*release'"
  log "$(hostd release 2>/dev/null | head -1)"
  if stop_here answers; then log "first run: $(first_run); chat: $(talked)"; return 0; fi

  # --- 3. the person's own part ------------------------------------------------------------------------
  echo "   Next in the app: your details, the 6-digit code from the email, and the API key."
  step setup.owner 3600 has_owner || return 1
  step setup.key 3600 has_key || return 1
  bold "3. Press Open Rouh, and write hello to it."
  echo "   This goes on by itself once Rouh has answered. If it does not, press Return here."
  local from end said=; from=$(date +%s); end=$((from + MINUTES * 60))
  while ! replied; do
    if [ -n "$STOP_AT" ]; then sleep 5; elif read -r -t 3 _ < /dev/tty; then said=1; break; fi
    [ "$(date +%s)" -lt "$end" ] || { fail chat.first-reply "no answer after $MINUTES minutes (chat: $(talked))"; return 1; }
  done
  if [ -z "$said" ]; then pass chat.first-reply "$(( $(date +%s) - from )) s after the key"
  elif ask "Did Rouh answer you?"; then pass chat.first-reply "you said so; seen from here: $(talked)"
  else fail chat.first-reply "you said it did not answer (chat: $(talked))"; return 1; fi
  pass whole-setup "$(( ($(date +%s) - BEGAN) / 60 )) minutes from the start to the first reply"
  local a; a="$(core python manage.py shell -c 'from rouh import relay; print(relay.address())' 2>/dev/null | tail -1)"
  case "$a" in
    https://*) check address.opens "its own web address did not answer" curl -fsS -m 20 -o /dev/null "$a/healthz" ;;
    *) skip address.opens "this Rouh has no address of its own yet" ;;
  esac

  # --- 4. sleep and wake -------------------------------------------------------------------------------
  if [ -n "$STOP_AT" ]; then skip sleep.wake "nobody is here to wake it"
  elif ask "May the Mac sleep now? Leave it two minutes, then wake it and sign in. Save your work first."; then
    local woke; woke="$(sysctl -n kern.waketime)"
    kill "$AWAKE" 2>/dev/null; sleep 1; pmset sleepnow >/dev/null
    if wait_for 900 sh -c "[ \"\$(sysctl -n kern.waketime)\" != '$woke' ]"; then
      step sleep.wake 120 answers
    else skip sleep.wake "this Mac did not go to sleep"; fi
    caffeinate -dims -w $$ &
  else skip sleep.wake "not wanted"; fi
  return 0
}
watch_it || {
  # What the app wrote down, for whoever reads the file: scrubbed like the rest.
  for f in "$LIB/Logs/Rouh/app.log" "$LIB/Logs/Rouh/hostd.log"; do
    [ -f "$f" ] && { log "--- the last lines of $(basename "$f")"; tail -60 "$f" | clean >> "$LOG"; }
  done
  note "It stopped there. The file says where."
}
crash_check
while [ -n "$STOP_AT" ] && [ -n "${ROUH_CHECK_HOLD:-}" ] && [ -e "$ROUH_CHECK_HOLD" ]; do sleep 2; done

if [ -n "$KEEP" ]; then
  note "Rouh was left on this Mac (--keep). --undo removes it."
else
  word "Look around as long as you like. To take Rouh off this Mac," REMOVE
  rm -f "$MINE/Rouh for Mac.dmg"
  take_off || note "Run the same line with --undo at its end to try again."
  [ -n "$HAD_DOCKER" ] || ! there "$HOME/.docker" || note "A .docker folder is new in your home folder; nothing of Rouh's should have made it."
fi
trap - INT TERM
finish; status=$?
[ -n "$STOP_AT" ] || echo "Last, by hand: delete the test account at https://rouh.land/registry/birth/account/ and the API key, if you made one for this."
exit $status
