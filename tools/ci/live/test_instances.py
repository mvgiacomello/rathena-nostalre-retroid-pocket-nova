"""Instances with nobody to party with: the player walks up to the NPC alone and gets in."""
import re
import time
import unittest

from client import Client
from servers import ROOT, Servers


class NoGates(unittest.TestCase):
    def test_no_instance_wants_a_second_player(self):
        wants = {}
        for path in sorted((ROOT / "npc").rglob("*.txt")):
            for call in re.finditer(r"instance_check_party\s*\([^,()]*(?:\([^()]*\))?[^,()]*,\s*(\d+)", path.read_text(errors="replace")):
                if int(call[1]) > 1:
                    wants[str(path.relative_to(ROOT))] = int(call[1])
        self.assertEqual(wants, {})


class Alone(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = cls.enterClassContext(Servers(battle="population_engine_enable: off\n"))

    def enter_the_tower(self, client):
        """The Tower Protection Stone's menu: generate the dungeon, then enter it."""
        client.warp("e_tower", 81, 102)
        stone = client.ask("npc", "Tower Protection Stone")[0]
        for choice in (1, 2):
            client.click(stone)
            time.sleep(1)  # the first click makes the party
            client.next(stone)
            time.sleep(0.3)
            client.choose(stone, choice)
            time.sleep(1.5)
            client.end_dialog(stone)
        return client.until(lambda w: "#" in w[0], "where")[0]

    def test_a_player_in_no_party_gets_one_and_enters(self):
        client = Client(self.servers, "player", "Solo")
        client.ask("level", 7, 99, "skills")
        client.warp("prontera", 153, 190)
        master = client.ask("npc", "Job Master")[0]
        client.click(master)  # an NPC like any other makes none
        time.sleep(1)
        client.end_dialog(master)
        self.assertEqual(client.ask("party")[0], 0)
        self.enter_the_tower(client)
        self.assertEqual(client.ask("partyname"), ["Solo Party", 1])
        client.ask("end_instance")
        client.until(lambda w: "#" not in w[0], "where")

    def test_a_taken_party_name_is_no_dead_end(self):
        first = Client(self.servers, "gm", "Twin")
        first.chat("@party Copycat Party")
        first.until(lambda p: p[0] != 0, "party")
        client = Client(self.servers, "second", "Copycat")
        client.ask("level", 7, 99, "skills")
        self.enter_the_tower(client)
        self.assertEqual(client.ask("partyname"), [f"Party {client.char}", 1])


if __name__ == "__main__":
    unittest.main()
