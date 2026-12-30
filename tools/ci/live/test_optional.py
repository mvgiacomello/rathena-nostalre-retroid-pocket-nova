"""The scripts that come switched off: each loads without a word, on top of all that is on, and does its work. (Card Seller is
not among them: it reads the item database from SQL tables this fork has none of.)"""
import re
import time
import unittest

from client import Client
from servers import ERA, ROOT, Servers

CUSTOM = ["platinum_skills", "breeder", "itemmall", "card_remover", "item_signer", "etc/mvp_room", "etc/mvp_arena",
          "etc/bank", "etc/quest_warper", "events/mvp_ladder", "quests/hunting_missions", "quests/questboard"]
EVENTS = ["valentinesday_2009"]
if ERA == "renewal":  # their items are Renewal's
    CUSTOM += ["booster"]
    EVENTS += ["easter_2010", "halloween_2013", "christmas_2013"]


class Optional(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scripts = [f"npc/custom/{name}.txt" for name in CUSTOM] + [f"npc/events/{name}.txt" for name in EVENTS]
        missing = [name for name in scripts if not (ROOT / name).is_file()]
        if missing:
            raise AssertionError(f"no such script: {missing}")
        cls.scripts = scripts
        cls.servers = cls.enterClassContext(Servers(battle="population_engine_enable: off\n", npcs=scripts))
        cls.client = Client(cls.servers, "player", "Curious")
        cls.client.ask("level", 7, 99, "skills")
        cls.client.ask("stats", 90)

    def tearDown(self):
        self.assertEqual(self.servers.problems(), [])
        self.assertEqual(self.servers.problems("char-server"), [])

    def test_they_load(self):
        self.assertEqual(self.servers.problems(), [])

    def test_a_word_with_each(self):
        """Every one that stands on a map answers a click."""
        placed = re.compile(r"^([a-z0-9_@]+),(\d+),(\d+),\d\t(?:script|duplicate\([^\t]*\))\t([^\t]+)\t(?!-1|HIDDEN|111,|844,|45,)", re.M)
        spoken = 0
        for name in self.scripts:
            if name.endswith("etc/quest_warper.txt"):
                continue  # one script in every town, and in the Warper's place there: see below
            for map_, x, y, npc in placed.findall((ROOT / name).read_text(errors="replace")):
                with self.subTest(script=name, npc=npc):
                    unit = self.client.ask("npcat", map_, x, y)[0]
                    self.assertNotEqual(unit, 0)
                    if self.client.ask("where")[0] != map_ or "itemmall" not in name:
                        self.client.warp(map_, x, y)
                    self.client.talk(unit, patience=1)
                    self.assertEqual(self.servers.problems(), [])
                    spoken += 1
        self.assertGreater(spoken, 20)

    def test_the_explorer_warper_learns_a_town(self):
        self.client.warp("geffen", 120, 65)
        warpra = re.search(r"^geffen,(\d+),(\d+),\d\t", (ROOT / "npc/custom/etc/quest_warper.txt").read_text(errors="replace"), re.M)
        self.assertIsNotNone(warpra)
        self.client.warp("geffen", *warpra.groups())
        self.client.talk(self.client.ask("npcat", "geffen", *warpra.groups())[0])

    def test_an_mvp_in_a_room_of_ones_own(self):
        self.client.ask("set", "Zeny", 1000000)
        self.client.warp("prontera", 149, 172)
        self.client.talk(self.client.ask("npcat", "prontera", 148, 174)[0], 1, 3)
        self.assertEqual(self.client.until(lambda w: w[0] != "prontera", "where")[0], "06guild_01")
        room = re.search(r"^06guild_01,(\d+),(\d+)", (ROOT / "npc/custom/etc/mvp_room.txt").read_text(errors="replace"), re.M)
        summoner = self.client.ask("npcat", "06guild_01", *room.groups())[0]
        self.assertEqual(self.client.ask("mobs")[0], 0)
        self.client.warp("06guild_01", *room.groups())
        self.client.talk(summoner, 2, 5)
        self.client.until(lambda m: m[0] >= 1, "mobs")  # it brings its own
        self.assertEqual(self.client.ask("vitals")[3], 800000)
        self.client.ask("clear")
        self.client.warp("prontera", 150, 189)

    def test_a_hunting_mission(self):
        self.client.warp("prontera", 151, 185)
        hunter = self.client.ask("npcat", "prontera", 152, 187)[0]
        self.client.talk(hunter)  # who she is
        self.client.talk(hunter, 1)
        wanted = [self.client.ask("get", f"Mission{i}")[0] for i in range(4)]
        self.assertEqual(len(set(wanted)), 4)
        self.assertTrue(all(1000 < mob < 2000 for mob in wanted), wanted)
        self.client.warp("prt_fild08", 170, 200)
        self.client.ask("set", "Mission0", 1002)  # a Poring: some of the others are hardly ever hit
        prey = self.client.ask("monster", 1002, 1)[0]
        self.client.ask("weaken", prey, 1)
        for _ in range(40):
            if self.client.ask("mob", prey)[1] == 0:
                break
            self.client.attack(prey)  # again: it may have walked off
            time.sleep(0.5)
        self.client.until(lambda count: count[0] == 1, "get", "Mission0_")
        for i in range(4):
            self.client.ask("set", f"Mission{i}_", 100)
        before = self.client.ask("vitals")[3]
        self.client.warp("prontera", 151, 185)
        self.client.talk(hunter, 1)  # how it stands: done
        self.assertEqual(self.client.ask("get", "Mission_Total"), [1])
        self.assertGreater(self.client.ask("vitals")[3], before)
        self.client.talk(hunter, 4)  # the best hunters
        self.client.wait_seen("^0055FFCurious")
