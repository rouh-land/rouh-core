#!/bin/sh
#
# What systemd starts. **Installed outside the checkout**, beside it (for
# example /var/www/rouh/run-server.sh next to the checkout at
# /var/www/rouh/app), and this is the copy to install from.
#
# It exists because of one thing only: a deploy that fails is rolled back to
# the commit before it, and a unit file naming a module by hand cannot be
# rolled back with it. The package was once `jarvis/` and is `rouh/` now, so an
# ExecStart that named either one would have made every rollback across the
# rename come up dead. This asks the checkout instead.
#
# It can go once nothing on main still has a `jarvis/` to roll back to, which
# is a decision to take with RENAME.md open, not a tidy-up.
#
# Everything else - the port, the host, the ping timings - is here rather than
# in the unit so that there is one place to read it. The folders, the port and
# the host are settings (deploy/installation.env.example), read from the
# service's environment.
set -eu

APP="${ROUH_APP_DIR:-${JARVIS_APP_DIR:-/var/www/rouh/app}}"
VENV="${ROUH_VENV:-${JARVIS_VENV:-/var/www/rouh/.venv}}"
PORT="${ROUH_PORT:-${JARVIS_PORT:-8021}}"
HOST="${ROUH_HOST:-${JARVIS_HOST:-127.0.0.1}}"

cd "$APP"
if [ -d rouh ]; then
  MODULE=rouh.server:app
elif [ -d jarvis ]; then
  MODULE=jarvis.server:app
else
  echo "run-server.sh: there is no rouh/ and no jarvis/ in $APP" >&2
  exit 1
fi

# Two of glibc's memory pools for all the threads, not one per thread: with one each, freed
# memory stayed with the thread that freed it, and the server held 9.9 GB idle (rouh/memtrim.py).
MALLOC_ARENA_MAX="${MALLOC_ARENA_MAX:-2}"
export MALLOC_ARENA_MAX

# A container's process starts allowed 1,024 open files. The one program ran out of the same number on
# 31 December 2026 (one/program.py, raise_open_files), and every open page, database and outside
# connection is one here. Where the machine allows less, it stays as it is.
ulimit -Sn 65536 2>/dev/null || true

# Told to stop, it lets the requests it is answering finish, for 15 seconds at most. A deploy kills it at 30
# (guard/bin/rouh-guard-run) and stopping the rest takes about 10: on 25 December 2026 one request of 19
# seconds left a second to spare, and one a little longer would have had Rouh killed before it wrote down
# that it went on purpose (rouh/restarts.py).
exec "$VENV/bin/python" -m uvicorn "$MODULE" \
  --host "$HOST" --port "$PORT" --timeout-graceful-shutdown 15 \
  --ws-ping-interval 20 --ws-ping-timeout 20
