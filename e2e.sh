#!/usr/bin/env bash
#
# The browser environment: the venv, the browser, and a real app to drive.
#
# There are no committed tests in this repository at all. A feature proves
# itself: a real browser driven at it live, over Playwright MCP, by whoever
# built it, and a Python check they write, run and throw away. AGENTS.md says
# how.
#
# What is left here is the part that was always the valuable part, and it is
# kept working:
#
#   ./e2e.sh                     build .venv-e2e and the browser, and say so
#   ./e2e.sh ready               link a ready venv and find or make PostgreSQL, and say so
#   ./e2e.sh serve               stand Rouh up and hold it, for a browser
#   ./e2e.sh serve --list        name the worlds tests/e2e/conftest.py builds
#   ./e2e.sh serve one_deploy_world      stand one of the others up
#   ./e2e.sh visual              the screenshot comparisons (--update: new baselines)
#   ./e2e.sh visual --capture-before .one/tmp/before  this refactor's fresh before pictures
#   ./e2e.sh visual --compare-before .one/tmp/before  compare after with that same set
#   ./e2e.sh tests/e2e/whatever.py       a test file you wrote yourself
#
# Anything else after ./e2e.sh still goes straight to pytest, so a throwaway
# test you write while you are working runs the same way it always did. Nothing
# this does reaches the network or spends a token.
set -euo pipefail
cd "$(dirname "$0")"

# Nothing started from here ever lands into the server's own landing directory.
# A conflict record written there is a question read out to the owner, and on 18
# October 2026 six were: the one program's old tests, brought back from history
# by a nightly run and run through here, landed into /srv/rouh-land and reached
# the owner as real decisions. So every test, world and check this starts gets a
# landing directory of its own, unless it was already given one that is not the
# server's. (rouh/conflicts.py refuses such a record as well; this is the first
# of the two locks.)
real_land=$(realpath -m /srv/rouh-land)
said_land="${ROUH_LAND_DIR:-${JARVIS_LAND_DIR:-/srv/rouh-land}}"
if [ "$(realpath -m "$said_land")" = "$real_land" ]; then
  ROUH_LAND_DIR=$(mktemp -d "${TMPDIR:-/tmp}/rouh-land-XXXXXX")
  JARVIS_LAND_DIR="$ROUH_LAND_DIR"
  export ROUH_LAND_DIR JARVIS_LAND_DIR
fi

VENV=.venv-e2e
REQ=tests/e2e/requirements.txt
STAMP="$VENV/.installed-from"

python_for_venv() {
  # The interpreter pyenv names in .python-version (3.12.14, what the server
  # runs), when pyenv has it; otherwise whatever 3.12 is on the PATH.
  if command -v pyenv >/dev/null 2>&1 && p="$(pyenv which python3.12 2>/dev/null)"; then
    echo "$p"; return
  fi
  for p in "$HOME/.pyenv/versions/$(cat .python-version 2>/dev/null)/bin/python3" python3.12; do
    command -v "$p" >/dev/null 2>&1 && { echo "$p"; return; }
  done
  echo "no python 3.12 found: pyenv install $(cat .python-version 2>/dev/null)" >&2
  exit 1
}

# uv installs, as it does for the project itself (pyproject.toml); pip when a
# machine has no uv yet.
install() {
  if command -v uv >/dev/null 2>&1; then
    uv pip install --quiet --python "$VENV/bin/python" "$@"
  else
    "$VENV/bin/python" -m pip install --quiet "$@"
  fi
}

# A ready test world from what this machine already has (`rouh/build_faster.py`, world_ready).
# Every run's checkout is new, and making .venv-e2e takes minutes: another checkout's, made from
# the same requirements, is linked instead. Only one that is the same is taken, so nothing here
# ever installs into a venv another run is using.
want=$(cat "$REQ" rouh/requirements.txt one/requirements.txt | sha256sum | cut -d' ' -f1)
# A link to a checkout that has since been cleaned away leads nowhere: on 29 November 2026 a
# run's world lost its libraries half way through, when the run it had borrowed them from ended.
if [ -L "$VENV" ] && [ ! -e "$VENV/bin/python" ]; then
  echo "e2e: $VENV led to $(readlink "$VENV"), which is gone; finding another"
  rm -f "$VENV"
fi
if [ ! -e "$VENV" ] && [ -z "${ROUH_E2E_OWN_VENV:-}" ]; then
  for other in $(ls -dt ../*/"$VENV" 2>/dev/null); do
    [ -L "$other" ] && continue
    [ "$(cat "$other/.installed-from" 2>/dev/null || true)" = "$want" ] || continue
    "$other/bin/python" -c "import django, playwright" >/dev/null 2>&1 || continue
    ln -s "$(realpath "$other")" "$VENV"
    echo "e2e: using the ready $VENV of $(realpath "$other")"
    break
  done
fi

# The PostgreSQL a test world makes its throwaway database with (rouh/testing/postgres.py): the
# machine's own when it has one, else one made once for every run on this machine, in the home
# folder, with micromamba (PostgreSQL 18 and pgvector, which Rouh's migrations need).
SHARED_PG="${ROUH_E2E_PG:-$HOME/.local/share/rouh-e2e/pg}"
find_micromamba() {
  for m in "$(command -v micromamba 2>/dev/null || true)" "$HOME/.local/bin/micromamba" \
           $(ls -dt ../*/.one/tmp/micromamba ../*-mm/bin/micromamba 2>/dev/null); do
    [ -n "$m" ] && [ -x "$m" ] && "$m" --version >/dev/null 2>&1 && { echo "$m"; return; }
  done
}
pg_ready() {
  # $1: make it when there is none.
  if [ -n "${ROUH_PG_BIN:-}" ] || command -v initdb >/dev/null 2>&1; then return 0; fi
  if [ -x "$SHARED_PG/bin/initdb" ] && "$SHARED_PG/bin/initdb" --version >/dev/null 2>&1; then
    export ROUH_PG_BIN="$SHARED_PG/bin"; return 0
  fi
  [ "${1:-}" = "make" ] || return 0
  local mm; mm=$(find_micromamba || true)
  if [ -z "$mm" ]; then
    mkdir -p "$HOME/.local/bin"
    echo "e2e: fetching micromamba"
    curl -fsSL "https://micro.mamba.pm/api/micromamba/linux-$( [ "$(uname -m)" = aarch64 ] && echo aarch64 || echo 64)/latest" \
      | python3 -c 'import sys, tarfile; tarfile.open(fileobj=sys.stdin.buffer, mode="r|bz2").extractall(sys.argv[1], filter="data")' "$HOME/.local" \
      && [ -x "$HOME/.local/bin/micromamba" ] && mm="$HOME/.local/bin/micromamba"
    # (Python unpacks it: a worker may have no bzip2 for tar -j.)
  fi
  [ -n "$mm" ] || { echo "e2e: no micromamba, and none could be fetched: set ROUH_PG_BIN" >&2; return 0; }
  echo "e2e: making the machine's PostgreSQL for test worlds in $SHARED_PG (a minute or two, once)"
  mkdir -p "$(dirname "$SHARED_PG")"
  # One run makes it; another that asks meanwhile waits for it.
  (
    flock 9
    [ -x "$SHARED_PG/bin/initdb" ] || MAMBA_ROOT_PREFIX="$(dirname "$SHARED_PG")/mamba" "$mm" create -y -q \
      -p "$SHARED_PG" -c conda-forge "postgresql>=18" pgvector >/dev/null
  ) 9>"$(dirname "$SHARED_PG")/.making"
  if [ -x "$SHARED_PG/bin/initdb" ]; then export ROUH_PG_BIN="$SHARED_PG/bin"; fi
}

if [ ! -x "$VENV/bin/python" ]; then
  echo "e2e: making $VENV"
  if command -v uv >/dev/null 2>&1; then
    uv venv --quiet --python "$(python_for_venv)" "$VENV"
  else
    "$(python_for_venv)" -m venv "$VENV"
    "$VENV/bin/python" -m pip install --quiet --upgrade pip
  fi
fi

# Reinstall only when the requirements have actually changed.
if [ "$(cat "$STAMP" 2>/dev/null || true)" != "$want" ]; then
  echo "e2e: installing $REQ (a few minutes the first time)"
  install -r "$REQ"
  # Only Chromium. It lands in ~/.cache/ms-playwright and is skipped once it is
  # there, so this is fast on every run but the first.
  #
  # A download Playwright has no build for does not stop the run. The pinned
  # version refuses outright on a distribution newer than it knows about - "does
  # not support chromium on ubuntu26.04-x64" - and with `set -e` that took the
  # whole run down before anything had started, on a machine whose
  # ~/.cache/ms-playwright already had the browser. So it is said out loud and
  # the run carries on: if there really is no browser here, whatever wanted one
  # says so itself.
  "$VENV/bin/python" -m playwright install chromium || \
    echo "e2e: playwright would not install chromium here - using whatever is already in ~/.cache/ms-playwright"
  echo "$want" > "$STAMP"
fi

# A PostgreSQL already made for test worlds is found for whatever runs below.
pg_ready

# `./e2e.sh serve ...` stands one of conftest.py's worlds up and holds it, which
# is what a browser driven over MCP needs pointing at.
if [ "${1:-}" = "serve" ]; then
  shift
  pg_ready make
  exec "$VENV/bin/python" -m tests.e2e.serve "$@"
fi

# `./e2e.sh ready` makes the test world's tools ready and says what it used (world_ready).
if [ "${1:-}" = "ready" ]; then
  pg_ready make
  echo "e2e: ready. $VENV is $(realpath "$VENV")"
  if [ -n "${ROUH_PG_BIN:-}" ]; then
    echo "e2e: PostgreSQL for test worlds: $ROUH_PG_BIN (./e2e.sh serve finds it by itself)"
  elif command -v initdb >/dev/null 2>&1; then
    echo "e2e: PostgreSQL for test worlds: $(dirname "$(command -v initdb)")"
  else
    echo "e2e: no PostgreSQL for test worlds yet: set ROUH_PG_BIN" >&2
  fi
  exit 0
fi

# `./e2e.sh visual` is the screenshot comparisons, the one committed suite
# (tests/e2e/visual/conftest.py says why). `--update` takes new baselines on
# purpose; anything else goes to pytest, so `-k brief` picks one screen.
if [ "${1:-}" = "visual" ]; then
  shift
  pg_ready make
  args=()
  for a in "$@"; do
    if [ "$a" = "--update" ]; then export ROUH_VISUAL_UPDATE=1; else args+=("$a"); fi
  done
  # A before folder exists only during comparison. Without an explicit root,
  # pytest treats that option's directory as another input and changes node ids.
  exec "$VENV/bin/python" -m pytest -c tests/e2e/pytest.ini --rootdir=tests/e2e \
    tests/e2e/visual "${args[@]}"
fi

# Nothing asked for, and no test files to collect: this was the build, and the
# next step is a browser, not pytest.
if [ "$#" -eq 0 ] && ! ls tests/e2e/test_*.py >/dev/null 2>&1; then
  cat <<'DONE'

e2e: the venv and the browser are ready, and there are no committed tests to
     run. That is deliberate: every feature is proved by whoever builds it,
     with a real browser over Playwright MCP and a check of their own that is
     run and then thrown away.

     ./e2e.sh serve            Rouh, up and held, with an account to sign in
     ./e2e.sh serve --list     the other worlds conftest.py can build

     AGENTS.md, under "How a change is proved", has the whole sequence.

DONE
  exit 0
fi

# A file or folder named runs alone. Collecting tests/e2e beside it would also
# run the screenshot comparisons, two minutes of them, with every throwaway test.
for arg in "$@"; do
  if [ -e "${arg%%::*}" ]; then
    exec "$VENV/bin/python" -m pytest "$@"
  fi
done
exec "$VENV/bin/python" -m pytest tests/e2e "$@"
