#!/bin/bash
#
# Runs one command that fetches from outside services (an image build, a pull), and runs it again
# when, and only when, it failed because one of them did not answer.
#
#   tests/stack/again.sh docker build -q -f guard/Dockerfile -t rouh-guard:check .
#
# One run of Tests on main is some fifteen machines that each build or pull several images, and every
# one of those asks Docker Hub, ghcr.io and the package sites. On 2 January 2027 Docker Hub answered one of
# them "502 Bad Gateway" for a moment: one part of the stack test never started, and no release could be made.
#
# A failure of any other kind, a line of a Dockerfile that is wrong, a test, ends at once with the
# command's own exit code, and so does an outage that outlasts the tries. It is never put round a check.
# AGAIN_WAITS is how long it waits before each further try, in seconds.
set -uo pipefail

outside='(unexpected|received unexpected HTTP) status( code)?( from [A-Z]+ request to)?[^ ]*( https?://[^ ]+)?:? (429|5[0-9][0-9])'
outside+='|toomanyrequests|TLS handshake timeout|i/o timeout|connection reset by peer|connection refused|no such host'
outside+='|Temporary failure (in name resolution|resolving)|Client\.Timeout exceeded|context deadline exceeded'
outside+='|Failed to fetch .* (5[0-9][0-9] |Connection (failed|timed out)|Could not connect)'
outside+='|npm (error|ERR!) (code )?(ECONNRESET|ETIMEDOUT|EAI_AGAIN|E5[0-9][0-9])'
outside+='|curl: \((5|6|7|28|35|52|55|56)\)|returned error: (429|5[0-9][0-9])'

log="$(mktemp)"
trap 'rm -f "$log"' EXIT
read -r -a waits <<< "${AGAIN_WAITS-15 45 120}"
for wait in "${waits[@]}" ""; do
  # Its own words still come out as they are said, each on the stream it was said on.
  { "$@" 2>&1 >&3 | tee "$log" >&2; status=${PIPESTATUS[0]}; } 3>&1
  [ "$status" != 0 ] || exit 0
  # Only how it ended: a service that stumbled earlier and was asked again by the build is not why it failed.
  why="$(tail -n 40 "$log" | grep -Eo "$outside" | tail -n 1)"
  [ -n "$why" ] && [ -n "$wait" ] || exit "$status"
  echo "again: an outside service did not answer ($why); trying once more in $wait seconds" >&2
  sleep "$wait"
done
