#!/usr/bin/env bash
# nostalRE: plays on the servers tools/ci/nostalre.sh built: a client with no game logs in, fights, parties and leaves, and
# the tests in tools/ci/live ask the map server, its log and the database what came of it.
# Usage: tools/ci/live.sh renewal|classic [build folder [tests...]]   (a test: test_away, or test_away.Away.test_...)
# NOSTALRE_KEEP=1 keeps each run's folder: data, database and logs. Needs Python 3.11 and git.
set -euo pipefail
cd "$(dirname "$0")/../.."
era="${1:-}"
case "$era" in renewal | classic) ;; *) echo "usage: tools/ci/live.sh renewal|classic [build folder [tests...]]" >&2; exit 1 ;; esac
build="${2:-build/nostalre-$era}"
[ -x "$build/bin/map-server" ] || { echo "no servers in $build/bin: tools/ci/nostalre.sh $era first" >&2; exit 1; }
export NOSTALRE_ERA="$era" NOSTALRE_BIN="$(cd "$build/bin" && pwd)" PYTHONDONTWRITEBYTECODE=1
cd tools/ci/live
if [ $# -gt 2 ]; then
	exec python3 -m unittest -v "${@:3}"
fi
exec python3 -m unittest discover -v
