#!/usr/bin/env python3
"""nostalRE: can a player get to things? For one era, on the cells of the map caches: a new character starts on ground,
every warp ends on ground, and every shop on a map one can reach can be walked to, as can everybody in Izlude's houses.
Both eras play on the client's maps, which are Renewal's, so Classic must have the same cells: rAthena's own NPCs and warps
for the old towns are the ones that end up behind walls.
Usage: tools/ci/maps.py renewal|classic [server folder]"""
import collections
import pathlib
import re
import struct
import sys
import zlib

# Renewal's cache follows a newer client than the one most have (kRO 2025-07), which rAthena's own cells match
OWN_CELLS = {"gefenia04", "rag_fes", "ygg_fruit"}
# Warps that end in a wall in rAthena too, of things nobody meets alone: a guild event, instances and an episode 20 map
WALLS = {("schg_que01", 104, 140), ("1@mist", 104, 23), ("1@mist", 180, 63), ("un_myst", 108, 38)}
LOST = {"Peddler#dic"}  # in a sealed part of an El Dicastes house, in rAthena too
BLOCKED = (1, 5)  # wall, cliff
HEAD = re.compile(r"([\w@-]+),(\d+),(\d+),\d+\t+(\w+)(?:\([^\t]*\))?\t+([^\t]*)\t+([^\t{]*)")
SCRIPT_WARP = re.compile(r'"([\w@-]+)"\s*,\s*(\d+)\s*,\s*(\d+)')


def cache(path):
    data, at, maps = path.read_bytes(), 8, {}
    for _ in range(struct.unpack_from("<H", data, 4)[0]):
        name, width, height, size = struct.unpack_from("<12shhi", data, at)
        maps[name.split(b"\0")[0].decode()] = (width, height, data[at + 20:at + 20 + size])
        at += 20 + size
    return maps


class Maps:
    def __init__(self, *caches):
        self.caches, self.known = caches, {}

    def rooms(self, name):
        """The map's cells, each with the number of the room it is in: what one can walk to from it. 0: blocked."""
        if name not in self.known:
            found = next((c[name] for c in self.caches if name in c), None)
            self.known[name] = found and (*found[:2], self.flood(found[0], zlib.decompress(found[2])))
        return self.known[name]

    @staticmethod
    def flood(width, cells):
        rooms, number = [0] * len(cells), 0
        for start, kind in enumerate(cells):
            if rooms[start] or kind in BLOCKED:
                continue
            number += 1
            rooms[start], todo = number, [start]
            while todo:
                cell = todo.pop()
                x = cell % width
                for near in (cell - 1 if x else -1, cell + 1 if x < width - 1 else -1, cell - width, cell + width):
                    if 0 <= near < len(cells) and not rooms[near] and cells[near] not in BLOCKED:
                        rooms[near] = number
                        todo.append(near)
        return rooms

    def at(self, name, x, y, around=0, tall=None):
        """The rooms within so many cells of one."""
        if not (area := self.rooms(name)):
            return set()
        width, height, rooms = area
        tall = around if tall is None else tall
        return {(name, rooms[i + j * width]) for i in range(max(0, x - around), min(width, x + around + 1))
                for j in range(max(0, y - tall), min(height, y + tall + 1)) if rooms[i + j * width]}


def scripts(root, era):
    """The NPC files the map server loads, as map.cpp and the lists say."""
    files = []

    def read(name):
        for line in (root / name).read_text(errors="replace").splitlines():
            if entry := re.match(r"\s*(npc|delnpc|import):\s*(\S+)", line):
                kind, value = entry.groups()
                if kind == "import":
                    if (root / value).exists():
                        read(value)
                elif kind == "npc":
                    files.append(value)
                elif value in files:
                    files.remove(value)
    read(f"npc/{era}/scripts_main.conf")
    return files


def check(root, renewal):
    era = "re" if renewal else "pre-re"
    problems = []
    caches = {name: cache(root / "db" / name / "map_cache.dat") for name in ("re", "pre-re")}
    maps = Maps(caches[era], cache(root / "db/map_cache.dat"))
    if not renewal:
        problems += [f"db/pre-re/map_cache.dat: {name} has not the cells of db/re/map_cache.dat" for name, cells in
                     caches["re"].items() if name not in OWN_CELLS and caches["pre-re"].get(name) != cells]

    conf = (root / "conf/char_athena.conf").read_text(errors="replace")
    starts = re.search(rf"^start_point{'' if renewal else '_pre'}: (.*)", conf, re.M)[1].split(":")
    for start in starts:
        name, x, y = start.strip().split(",")
        if not maps.at(name, int(x), int(y)):
            problems.append(f"conf/char_athena.conf: a new character starts in a wall, {start}")

    leads = collections.defaultdict(set)  # from a room to rooms
    wanted, anywhere = [], set()
    for file in scripts(root, era):
        source = (root / file).read_text(errors="replace")
        source = re.sub(r"/\*.*?\*/", lambda m: "\n" * m[0].count("\n"), source, flags=re.S)
        for number, line in enumerate(source.split("\n"), 1):
            line = re.sub(r"//.*", "", line)
            for name, x, y in SCRIPT_WARP.findall(line):  # whoever sends one there: taken as open to all
                anywhere |= maps.at(name, int(x), int(y))
            if not (head := HEAD.match(line)):
                continue
            name, x, y, kind, title, rest = head.groups()
            x, y = int(x), int(y)
            if kind.startswith("warp"):
                wide, tall, to, to_x, to_y = re.match(r"(\d+),(\d+),([\w@-]+),(\d+),(\d+)", rest.replace(" ", "")).groups()
                end = maps.at(to, int(to_x), int(to_y))
                if not end and (to_x, to_y) != ("0", "0") and (name, x, y) not in WALLS:  # 0,0: anywhere on the map
                    problems.append(f"{file}:{number}: the warp {title} ends in a wall, {to},{to_x},{to_y}")
                for room in maps.at(name, x, y, int(wide), int(tall)):
                    leads[room] |= end
            elif x and y and title.strip() not in LOST and ("shop" in kind or name == "izlude_in"):
                wanted.append((f"{file}:{number}: nobody can walk to {title} on {name},{x},{y}", maps.at(name, x, y, 5)))

    reached, todo = set(), [*maps.at("prontera", 156, 190), *anywhere]
    while todo:
        room = todo.pop()
        if room not in reached:
            reached.add(room)
            todo += leads[room]
    open_maps = {name for name, _ in reached}
    problems += [problem for problem, rooms in wanted if rooms and {n for n, _ in rooms} & open_maps and not rooms & reached]
    return problems


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("renewal", "classic"):
        sys.exit(__doc__)
    folder = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else pathlib.Path(__file__).resolve().parents[2]
    found = check(folder, sys.argv[1] == "renewal")
    print("\n".join(found) or f"ok    {sys.argv[1]} maps")
    sys.exit(bool(found))
