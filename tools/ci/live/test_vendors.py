"""The AI players' shops: there are some, with something in them, and nobody gets rich by selling it on to an NPC."""
import unittest

from client import Client
from servers import Servers


class Vendors(unittest.TestCase):
    def test_what_they_sell_and_for_how_much(self):
        # at the lowest prices the app offers, and with as many shops as it can have
        battle = "population_engine_enable: on\npopulation_engine_vendor_pct: 200\npopulation_engine_vendor_price_pct: 50\n"
        with Servers(battle=battle) as servers:
            client = Client(servers, "player", "Buyer")
            client.warp("prontera", 156, 190)
            shops = client.until(lambda ids: len(ids) > 40, "vendors", timeout=60)[:-1]
            pays, sold, open_shops = {}, set(), 0
            for shop in shops:
                stock = client.shop(shop, patience=2)
                open_shops += bool(stock)
                for item, amount, price in stock:
                    sold.add(item)
                    if item not in pays:
                        pays[item] = client.ask("pays", item)[0]
                    self.assertGreater(amount, 0)
                    self.assertGreaterEqual(price, pays[item] * 124 // 100, f"item {item}")  # Overcharge gives 24% more
            self.assertGreater(open_shops, len(shops) // 2)
            for item, what in ((984, "Oridecon"), (717, "Blue Gemstone"), (501, "Red Potion")):
                self.assertIn(item, sold, what)
            self.assertEqual(servers.problems(), [])
