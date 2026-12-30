"""@away: the client sends it when the game leaves the screen (src/map/away.hpp)."""
import time
import unittest

from client import Client
from servers import Servers

PORING, MINOROUS = 1002, 1149
FIELD = ("prt_fild08", 170, 370)
SM_PROVOKE = 6


class Away(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = cls.enterClassContext(Servers(battle="population_engine_enable: off\n"))
        cls.client = Client(cls.servers)
        cls.client.ask("level", 7, 60, "skills")
        cls.client.ask("stats", 90)

    def setUp(self):
        self.client.chat("@away off")
        self.client.warp(*FIELD)
        self.client.ask("clear")
        self.client.ask("heal")

    def away(self):
        self.client.chat("@away on")
        time.sleep(0.5)

    def fought(self):
        """A monster that has hit the player."""
        mob = self.client.ask("monster", MINOROUS, 1, 500000)[0]
        self.client.ask("sick", mob)
        self.client.until(lambda v: v[0] < v[1], "vitals")
        return mob

    def test_monsters_let_go_and_stay_off(self):
        mob = self.fought()
        self.away()
        self.assertEqual(self.client.ask("mob", mob)[0], 0)
        hp = self.client.ask("vitals")[0]
        self.client.ask("sick", mob)  # told to attack, it does not either
        time.sleep(4)
        self.assertGreaterEqual(self.client.ask("vitals")[0], hp)
        self.client.chat("@away off")
        self.client.ask("sick", mob)
        self.client.until(lambda v: v[0] < hp, "vitals")

    def test_the_character_is_saved_at_once(self):
        self.client.ask("set", "Zeny", 123456)
        self.away()
        time.sleep(1)
        self.assertEqual(self.servers.sql("SELECT zeny, last_map FROM `char` WHERE char_id = ?", self.client.char), [(123456, FIELD[0])])

    def test_its_own_fight_stops(self):
        mob = self.client.ask("monster", PORING, 1, 500000)[0]
        self.client.attack(mob)
        self.client.until(lambda m: m[1] < 500000, "mob", mob)
        self.away()
        time.sleep(1)
        hp = self.client.ask("mob", mob)[1]
        time.sleep(3)
        self.assertGreaterEqual(self.client.ask("mob", mob)[1], hp)

    def test_any_act_ends_it(self):
        """Safe and acting at once would be a cheat: each act makes it a target again."""
        x, y = self.client.ask("where")[1:]
        acts = {
            "walk": lambda mob: self.client.walk(x, y - 1),
            "attack": lambda mob: self.client.attack(mob),
            "skill": lambda mob: self.client.skill(SM_PROVOKE, 1, mob),
            "take": lambda mob: self.client.take(1),
            "sit": lambda mob: self.client.sit(),
            "command": lambda mob: self.client.chat("@resurrect"),
        }
        for name, act in acts.items():
            with self.subTest(act=name):
                self.client.ask("clear")
                self.client.ask("heal")
                mob = self.client.ask("monster", MINOROUS, 1, 500000)[0]
                self.away()
                act(mob)
                time.sleep(0.5)
                self.client.ask("sick", mob)
                self.client.until(lambda v: v[0] < v[1], "vitals")

    def test_talk_does_not_end_it(self):
        self.away()
        self.client.chat("brb")
        self.client.whisper("Nobody", "hello")
        mob = self.client.ask("monster", MINOROUS, 1)[0]
        self.client.ask("sick", mob)
        time.sleep(3)
        hp, full = self.client.ask("vitals")[:2]
        self.assertEqual(hp, full)

    def test_it_is_never_shown_as_chat(self):
        self.away()
        self.client.wait_seen("You are away.")
        self.assertNotIn(b"Solo : @away", self.client.seen)


class Pets(unittest.TestCase):
    def test_they_do_not_starve_with_nobody_there(self):
        """A night's sleep would be the end of a homunculus: one that starves is deleted."""
        battle = ("population_engine_enable: off\npet_hungry_delay_rate: 10\n"  # a Poring every 12 s, not 120
                  "homunculus_starving_rate: 100\nhomunculus_starving_delay: 1000\n")
        with Servers(battle=battle) as servers:
            client = Client(servers, "player", "Keeper")
            client.ask("level", 18, 90)  # an Alchemist
            client.ask("command", "@makehomun 6001")
            client.ask("makepet", PORING)
            egg = client.until(lambda e: e[0] >= 0, "egg")[0]
            client.ask("command", "@hatch")
            client.hatch(egg)
            start = client.until(lambda p: p[0] > 0 and p[3] > 0, "pets")
            client.until(lambda p: p[0] < start[0] and p[2] < start[2], "pets")  # they do get hungry
            client.chat("@away on")
            time.sleep(1.5)
            asleep = client.ask("pets")
            time.sleep(14)
            self.assertEqual(client.ask("pets"), asleep)
            client.chat("@away off")
            client.until(lambda p: p[0] < asleep[0], "pets")
            self.assertEqual(servers.problems(), [])


if __name__ == "__main__":
    unittest.main()
