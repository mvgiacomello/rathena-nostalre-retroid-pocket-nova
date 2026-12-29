#!/usr/bin/env bash
# nostalRE: builds the three servers of one era as the launcher does (SQLite, its packet version), runs this fork's unit
# tests, then has each server load everything it has once. Any error or warning in what they print fails.
# Usage: tools/ci/nostalre.sh renewal|classic [build folder]   (default build/nostalre-<era>, ignored by git)
# Needs CMake, Ninja, a C++17 compiler, zlib, Python 3 and sqlite3. Changes nothing in the checkout but that folder.
set -euo pipefail
cd "$(dirname "$0")/../.."
era="${1:-}"
case "$era" in
	renewal) flags="" ;;
	classic) flags=-DPRERE ;; # the era is compiled in
	*) echo "usage: tools/ci/nostalre.sh renewal|classic [build folder]" >&2; exit 1 ;;
esac
build="${2:-build/nostalre-$era}"
mkdir -p "$build"
build="$(cd "$build" && pwd)"

cmake -S . -B "$build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DENABLE_SQLITE=ON -DENABLE_WEB_SERVER=OFF \
	-DPACKETVER=20250716 -DCMAKE_CXX_FLAGS="$flags" -DCMAKE_RUNTIME_OUTPUT_DIRECTORY="$build/bin"
ninja -C "$build" ${NINJA_JOBS:+-j"$NINJA_JOBS"} login-server char-server map-server population-tests
ctest --test-dir "$build" --output-on-failure

# a copy of the data as the app ships it, tracked files and fresh import folders, so local settings stay out
data="$build/data"
rm -rf "$data" && mkdir -p "$data"
git ls-files -z conf db npc | tar --null -T - -cf - | tar -xf - -C "$data"
for tmpl in "$data"/conf/import-tmpl "$data"/conf/msg_conf/import-tmpl "$data"/db/import-tmpl; do
	[ -d "${tmpl%-tmpl}" ] || cp -r "$tmpl" "${tmpl%-tmpl}"
done
python3 -I tools/mysql2sqlite.py sql-files/main.sql sql-files/logs.sql sql-files/web.sql \
	sql-files/roulette_default_data.sql | sqlite3 -bail "$data/ragnarok.db" >/dev/null

bad=0
for server in login-server char-server map-server; do
	log="$build/$server.log" status=0
	# by name through the PATH: given a path, a server changes into the program's folder
	( cd "$data" && RA_SQLITE_DIR="$data" PATH="$build/bin:$PATH" "$server" --run-once ) > "$log" 2>&1 < /dev/null || status=$?
	# not its loads but how it runs: the default password, root in a container. A script's error has its text on the
	# next line, so that is shown too
	problems=$(LC_ALL=C awk '
		/\[(Error|Warning|Fatal Error)\]:|\[SQL\]: (DB error|Failed)/ && !/Using the default user\/password|running rAthena with root/ { print; getline; print }
	' "$log")
	if [ "$status" != 0 ] || [ -n "$problems" ]; then
		echo "FAIL  $era $server (exit $status), whole log in $log:"
		head -40 <<< "$problems"
		bad=1
	else
		echo "ok    $era $server"
	fi
done
exit $bad
