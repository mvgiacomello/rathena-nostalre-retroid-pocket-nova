"""The AI players of each era: classes, levels, stats and gear that a character there could have, and no error from any."""
import re
import time
import unittest

from client import Client
from servers import ERA, Servers
from test_classes import DB, TOP, jobs, trees

# towns, a beginner's field, the camp parties' maps, and dungeons from low to high in both eras
PLACES = [("prontera", 156, 190), ("izlude", 128, 140), ("morocc", 156, 93), ("prt_fild08", 170, 200), ("pay_fild08", 0, 0),
          ("gef_fild10", 0, 0), ("orcsdun01", 0, 0), ("ve_fild03", 0, 0), ("moc_fild17", 0, 0), ("gl_church", 0, 0),
          ("gl_cas01", 0, 0), ("abyss_01", 0, 0), ("lhz_dun03", 0, 0)]
# the levels of the ones on some maps: Classic's monsters are lower than Renewal's in the same place
EXPECTED = {"renewal": {"prt_fild08": (1, 15), "ve_fild03": (80, 120), "gl_church": (55, 95), "lhz_dun03": (100, 200)},
            "classic": {"prt_fild08": (1, 15), "ve_fild03": (30, 75), "gl_church": (45, 80), "lhz_dun03": (85, 99)}}[ERA]

RG_INTIMIDATE, PORING = 219, 1002
KICKERS = {4046, 4047}  # a Taekwon and a Star Gladiator fight with their feet; the rest have a weapon (the helper's -1: none)


def status_points():
    """What a character of each level has had to spend on stats."""
    table = (DB / "statpoint.yml").read_text()
    return {int(level): int(points) for level, points in re.findall(r"- Level: (\d+)\n\s+Points: (\d+)", table)}


def cost(stat):
    return sum(2 + (value - 1) // 10 if value < 100 else 16 + 4 * ((value - 100) // 5) for value in range(1, stat))


class Population(unittest.TestCase):
    maxDiff = None

    def test_they_could_be_players_of_this_era(self):
        numbers, points = jobs(), status_points()
        known = {numbers[name.replace("_", "").lower()] for name in trees()}
        # the ones on the last map go at once: a player does not cross the world in minutes
        battle = ("population_engine_enable: on\npopulation_engine_vending_enable: off\n"
                  "population_engine_demand_grace_ms: 1000\n")
        with Servers(battle=battle) as servers:
            client = Client(servers, "player", "Watcher")
            client.ask("level", 0, 99)
            wrong, clothes = [], set()
            for place, x, y in PLACES:
                client.warp(place, x, y)
                client.until(lambda found: len(found) > 5, "shells", timeout=60)
                time.sleep(5)  # the next rounds fill the map, and those here play on
                levels = []
                for shell in client.ask("shells")[:-1]:
                    job, *rest = client.ask("about", shell)
                    if job == "gone":
                        continue
                    level, *stats, weapon, armour = rest
                    levels.append(level)
                    clothes.add(client.ask("clothes", shell)[0])
                    if (job not in known or level > TOP or sum(map(cost, stats)) > points[level] or armour <= 0
                            or weapon <= 0 and job not in KICKERS):
                        wrong.append(f"{place}: job {job} level {level} stats {stats} of {points.get(level)} weapon {weapon} armour {armour}")
                low, high = EXPECTED.get(place, (1, TOP))
                if len(levels) < 4 or min(levels) < low or max(levels) > high:
                    wrong.append(f"{place}: levels {sorted(levels)}, not {low} to {high}")
            self.assertEqual(wrong, [])
            self.assertEqual(clothes - {-1}, {0, 1, 2, 3})  # what every class has a palette for in kRO's data
            self.assertEqual(servers.problems(), [])

    def test_a_snatch_loses_nobody(self):
        """It takes the Rogue along to another place of the map. A shell has no client to finish a warp: it was gone."""
        with Servers(battle="population_engine_enable: on\npopulation_engine_vending_enable: off\n") as servers:
            client = Client(servers, "player", "Watcher")
            client.warp("ve_fild03", 0, 0)
            client.until(lambda found: len(found) > 5, "shells", timeout=60)
            taken = 0
            for shell in client.ask("shells")[:-1] * 4:  # it can miss, or the shell is busy or out of SP
                before = client.ask("spot", shell)
                client.warp(*before)
                mob = client.ask("monster", PORING, 1, 900000)[0]
                client.ask("cast", shell, RG_INTIMIDATE, 5, mob)
                time.sleep(1.5)
                after = client.ask("spot", shell)
                self.assertEqual(after[0], "ve_fild03")
                taken += max(abs(after[1] - before[1]), abs(after[2] - before[2])) > 30
                if taken == 3:
                    return
            self.fail(f"it took {taken} shells along")


class Start(unittest.TestCase):
    def test_a_new_character_starts_where_its_era_does(self):
        with Servers(battle="population_engine_enable: off\n") as servers:
            client = Client(servers, "player", "Newborn")
            self.assertRegex(client.start_map, {"renewal": r"^iz_int(0[1-4])?$", "classic": r"^new_[1-5]-1$"}[ERA])
            where = client.ask("where")
            self.assertEqual(where[0], client.start_map)
            self.assertEqual(client.ask("walkable", *where), [1])
            self.assertEqual(client.ask("vitals")[0], client.ask("vitals")[1])
            for noise in (b"SVN", b"Git", b"rAthena"):
                self.assertFalse(noise in client.seen, noise)
            self.assertEqual(servers.problems("char-server"), [])
            self.assertEqual(servers.problems(), [])

    def test_only_renewal_offers_izludes_copies(self):
        with Servers(battle="population_engine_enable: off\n") as servers:
            client = Client(servers, "player", "Tourist")
            client.warp("izlude", 122, 102)
            client.click(client.ask("npc", "Channel Warp Official")[0])
            time.sleep(2)
            self.assertEqual(b"another copy of Izlude" in client.seen, ERA == "renewal")
