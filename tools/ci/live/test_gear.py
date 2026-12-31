"""@gearrefine and @gearenchant: what the client's Game Master page does to the gear a GM wears (src/custom/atcommand.inc)."""
import struct
import time
import unittest

from client import Client
from servers import ERA, Servers

KNIFE, SUNGLASSES, BOW, ARROW = 1201, 2201, 1701, 1750  # three card slots; it takes no refine
HAND, HEAD_MID = 2, 512  # places as the commands take them (EQP_)
EQI_HAND, EQI_HEAD_MID, EQI_AMMO = 9, 5, 14  # and as a script does
ACCESSORIES, EQI_ACCESSORIES = 8 | 128, (0, 1)
CURSED_STAR = 2748
HYDRA_CARD, STR_1, INT_3, FORGED = 4035, 4700, 4712, 255
ARCHER, SNIPER, KNIGHT = 3, 4012, 7
SUPREME_KING, PORING = 29436, 1002
HAT, COSTUME, COSTUME_VIEW = 2220, 19501, 137
HEAD_TOP, EQI_HEAD_TOP, LOOK_HEAD_TOP = 256, 6, 4
MAX_REFINE = {"renewal": 20, "classic": 10}[ERA]


class Gear(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = cls.enterClassContext(Servers(battle="population_engine_enable: off\n"))
        cls.client = Client(cls.servers, "gm", "Master")

    def setUp(self):
        self.client.ask("level", 0, 90)
        self.client.ask("strip")
        self.client.chat("@itemreset")
        self.client.until(lambda s: s[0] == -1, "stack", KNIFE)

    def wear(self, item, *cards):
        slots = " ".join(str(c) for c in (*cards, 0, 0, 0, 0)[:4])
        self.client.chat(f"@item2 {item} 1 1 0 0 {slots}")
        self.client.until(lambda s: s[0] != -1, "stack", item)
        self.client.ask("wear", item)

    def refused(self, command, says, place=EQI_HAND):
        before = self.client.ask("gear", place)
        self.client.seen = b""
        self.client.chat(command)
        self.client.wait_seen(says)
        self.assertEqual(self.client.ask("gear", place), before)

    def test_refines_to_the_level_asked_for(self):
        self.wear(KNIFE)
        for level in (7, 7, MAX_REFINE, 0):  # twice the same: it does not add up
            self.client.chat(f"@gearrefine {HAND} {level}")
            self.client.until(lambda g: g == [KNIFE, level, 0, 0, 0, 0], "gear", EQI_HAND)
        self.refused(f"@gearrefine {HAND} {MAX_REFINE + 1}", "Usage")
        self.refused(f"@gearrefine {HAND} -1", "Usage")
        self.refused(f"@gearrefine {HEAD_MID} 5", "You wear nothing there")

    def test_what_takes_no_refine_gets_none(self):
        self.wear(SUNGLASSES)
        self.refused(f"@gearrefine {HEAD_MID} 5", "cannot be upgraded", EQI_HEAD_MID)

    def test_an_enchant_counts_and_goes_again(self):
        self.wear(KNIFE)
        plain = self.client.ask("sp")[0]
        self.client.chat(f"@gearenchant {HAND} 4 {INT_3}")
        self.client.until(lambda g: g == [KNIFE, 0, 0, 0, 0, INT_3], "gear", EQI_HAND)
        self.assertGreater(self.client.ask("sp")[0], plain)
        self.client.chat(f"@gearenchant {HAND} 4 {STR_1}")  # another in its place
        self.client.until(lambda g: g[5] == STR_1, "gear", EQI_HAND)
        self.client.chat(f"@gearenchant {HAND} 4 0")
        self.client.until(lambda g: g[5] == 0, "gear", EQI_HAND)
        self.assertEqual(self.client.ask("sp")[0], plain)

    def test_whoever_wears_it_is_not_hurt(self):
        # it costs 300 HP to take off
        self.client.ask("level", SNIPER, 90)
        self.wear(CURSED_STAR)
        self.client.ask("full")
        self.client.chat(f"@gearenchant {ACCESSORIES} 4 {STR_1}")
        self.client.until(lambda s: s[0] != -1, "stack", CURSED_STAR)
        worn = [self.client.ask("gear", place) for place in EQI_ACCESSORIES]
        self.assertIn([CURSED_STAR, 0, 0, 0, 0, STR_1], worn)
        now, most = self.client.ask("hp")
        self.assertGreater(now, most - 300)

    def test_a_costume_stays_in_sight(self):
        self.wear(COSTUME)
        self.wear(HAT)
        self.client.seen = b""
        self.client.chat(f"@gearrefine {HEAD_TOP} 4")
        self.client.until(lambda g: g[:2] == [HAT, 4], "gear", EQI_HEAD_TOP)
        # the last word on the upper head is not the hat's
        looks = self.client.seen.split(struct.pack("<HIB", 0x1d7, self.client.account, LOOK_HEAD_TOP))
        self.assertGreater(len(looks), 1)
        self.assertEqual(struct.unpack_from("<I", looks[-1])[0], COSTUME_VIEW)

    @unittest.skipIf(ERA == "classic", "none of its enchants does something now and then")
    def test_what_an_enchant_did_now_and_then_ends_with_it(self):
        self.client.ask("level", KNIGHT, 90)
        self.client.ask("stats", 90)
        self.client.chat("@agi 89")
        self.wear(KNIFE)
        self.client.chat(f"@gearenchant {HAND} 4 {SUPREME_KING}")
        self.client.until(lambda g: g[5] == SUPREME_KING, "gear", EQI_HAND)
        self.client.attack(self.client.ask("monster", PORING, 1, 50000000)[0])
        self.client.until(lambda t: t[0] == 1, "turned", timeout=60)  # one hit in ten turns the player into a monster
        self.client.chat(f"@gearenchant {HAND} 4 0")
        self.client.until(lambda g: g[5] == 0, "gear", EQI_HAND)
        self.client.until(lambda t: t[0] == 0, "turned")
        mob = self.client.ask("monster", PORING, 1, 50000000)[0]
        self.client.attack(mob)
        turned = [self.client.ask("turned")[0] for _ in range(40) if not time.sleep(0.5)]
        self.assertLess(self.client.ask("mob", mob)[1], 50000000, "it was not fought")
        self.assertNotIn(1, turned)

    def test_a_card_and_a_makers_name_stay(self):
        self.wear(KNIFE, HYDRA_CARD)
        self.refused(f"@gearenchant {HAND} 1 {INT_3}", "There is a card in this slot")
        self.refused(f"@gearenchant {HAND} 1 0", "There is a card in this slot")
        self.refused(f"@gearenchant {HAND} 2 {HYDRA_CARD}", "This is not an enchant")
        self.refused(f"@gearenchant {HAND} 5 {INT_3}", "Usage")
        self.client.chat(f"@gearenchant {HAND} 2 {INT_3}")
        self.client.until(lambda g: g == [KNIFE, 0, HYDRA_CARD, INT_3, 0, 0], "gear", EQI_HAND)
        self.client.ask("strip")
        self.client.chat("@itemreset")
        self.client.until(lambda s: s[0] == -1, "stack", KNIFE)
        self.wear(KNIFE, FORGED)
        self.refused(f"@gearenchant {HAND} 4 {INT_3}", "maker's name")

    def test_a_bow_keeps_its_arrows(self):
        self.client.ask("level", ARCHER, 90)
        self.wear(BOW)
        self.client.ask("item", ARROW, 10)
        self.client.ask("wear", ARROW)
        self.assertEqual(self.client.ask("gear", EQI_AMMO)[0], ARROW)
        self.client.chat(f"@gearrefine {HAND} 4")
        self.client.until(lambda g: g[:2] == [BOW, 4], "gear", EQI_HAND)
        self.assertEqual(self.client.ask("gear", EQI_AMMO)[0], ARROW)

    def test_only_a_gm_may(self):
        player = Client(self.servers, "player", "Somebody")
        player.ask("item", KNIFE, 1)
        player.ask("wear", KNIFE)
        player.chat(f"@gearrefine {HAND} 9")
        player.chat(f"@gearenchant {HAND} 4 {INT_3}")
        player.ask("ping")
        self.assertEqual(player.ask("gear", EQI_HAND), [KNIFE, 0, 0, 0, 0, 0])


if __name__ == "__main__":
    unittest.main()
