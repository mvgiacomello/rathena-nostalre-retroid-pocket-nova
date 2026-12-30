"""What the player did is in the database whatever stops the servers, and in whatever order."""
import signal
import sqlite3
import time
import unittest

from client import Client
from servers import Servers

ACHIEVEMENT = 110000  # one of both eras that nothing here earns by itself


class Saves(unittest.TestCase):
    def setUp(self):
        servers = Servers(battle="population_engine_enable: off\n")
        servers.conf("inter_server.yml", "Body:\n  - ID: 1\n    Name: Another\n    Table: storage\n")
        self.servers = self.enterContext(servers)
        self.client = Client(self.servers)
        self.client.warp("prontera", 150, 180)

    def saved(self):
        return self.servers.sql("SELECT zeny, last_map, online FROM `char`")[0]

    def test_both_told_to_stop_at_once(self):
        """The map server sends its last saves while the char server is stopping: they are read all the same."""
        self.client.ask("set", "Zeny", 777)
        self.client.ask("item", 501, 7)
        self.servers.signal("char-server")
        self.servers.signal("map-server")
        self.assertEqual(self.servers.ended("map-server"), 0)
        self.assertEqual(self.servers.ended("char-server"), 0)
        self.assertEqual(self.saved(), (777, "prontera", 0))
        self.assertEqual(self.servers.sql("SELECT amount FROM inventory WHERE nameid = 501"), [(7,)])
        self.assertIn("has disconnected", self.servers.log("char-server"))

    def test_a_map_server_that_plays_on_does_not_hold_it_up(self):
        self.servers.signal("char-server")
        start = time.monotonic()
        self.assertEqual(self.servers.ended("char-server"), 0)
        self.assertLess(time.monotonic() - start, 9)  # the app gives it 10

    def test_nothing_is_lost_or_torn_when_all_are_killed(self):
        self.client.ask("set", "Zeny", 4242)
        self.client.ask("item", 501, 3)
        self.client.chat("@away on")
        time.sleep(1.5)
        for name in ("map-server", "char-server", "login-server"):
            self.servers.signal(name, signal.SIGKILL)
            self.servers.ended(name)
        db = sqlite3.connect(self.servers.db)
        self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
        db.close()
        self.assertEqual(self.saved()[:2], (4242, "prontera"))
        self.assertEqual(self.servers.sql("SELECT amount FROM inventory WHERE nameid = 501"), [(3,)])
        self.servers.start()
        self.assertEqual(Client(self.servers, create=False).ask("vitals")[3], 4242)

    def test_a_save_the_disk_refused_is_made_again(self):
        """The database takes every query of a save and then not the whole, as with a full disk."""
        client = self.client
        client.ask("set", "Zeny", 100)
        client.ask("set", "QUEST_STEP", 1)
        client.ask("set", "QUEST_OVER", 1)
        client.chat("@away on")
        self.until_saved(100)
        self.full_disk()
        client.ask("set", "Zeny", 200)
        client.ask("set", "QUEST_STEP", 2)
        client.ask("set", "QUEST_OVER", 0)
        client.chat("@away on")
        self.servers.wait_log("char-server", "FOREIGN KEY constraint failed")
        self.assertEqual(self.saved()[0], 100)
        self.room_again()
        client.chat("@away on")  # the same character as before: there is room now
        self.until_saved(200)
        self.until_steps([("QUEST_STEP", 2)])

    def test_variables_the_disk_refused_are_there_on_return(self):
        """Even when the player left before there was room again."""
        client = self.client
        client.ask("set", "QUEST_STEP", 1)
        self.until_steps([("QUEST_STEP", 1)])
        self.full_disk()
        client.ask("set", "QUEST_STEP", 2)
        client.logout()
        self.servers.wait_log("map-server", "logged off")
        time.sleep(1)
        self.assertEqual(self.steps(), [("QUEST_STEP", 1)])
        self.room_again()
        self.assertEqual(Client(self.servers, create=False).ask("get", "QUEST_STEP"), [2])

    def test_an_older_refused_variable_does_not_come_back(self):
        """Refused by a full disk, then changed while another program held the database: the newer value stays."""
        client = self.client
        client.ask("set", "QUEST_STEP", 1)
        self.until_steps([("QUEST_STEP", 1)])
        self.full_disk()
        client.ask("set", "QUEST_STEP", 2)
        self.servers.wait_log("char-server", "FOREIGN KEY constraint failed")
        self.room_again()
        db = sqlite3.connect(self.servers.db, timeout=10, isolation_level=None)
        db.execute("BEGIN IMMEDIATE")
        client.ask("set", "QUEST_STEP", 3)
        self.servers.wait_log("char-server", "database is locked")  # no transaction then; its queries wait their turn
        db.execute("ROLLBACK")
        db.close()
        time.sleep(1)
        client.chat("@away on")
        time.sleep(2)
        self.assertEqual(self.steps(), [("QUEST_STEP", 3)])

    def test_a_deposit_and_a_withdrawal_the_disk_refused(self):
        """The map server sends the storage once, when it changed, but the inventory with every save."""
        client = self.client
        client.ask("item", 501, 10)
        self.store(4)
        self.until_items(6, 4)
        for amount, inventory, storage in ((2, 4, 6), (-5, 9, 1)):
            with self.subTest(amount=amount):
                self.full_disk()
                self.store(amount)
                self.until_refused()
                self.room_again()
                client.chat("@away on")
                self.until_items(inventory, storage)
                time.sleep(1)  # and it stays so
                self.assertEqual(self.items(), (inventory, storage))

    def test_a_deposit_the_disk_refused_is_there_on_return(self):
        """Back before there is room: the player finds what the last save had, all of it, and goes on from there."""
        client = self.client
        client.ask("item", 501, 10)
        client.ask("set", "Zeny", 100)
        self.store(4)
        self.until_items(6, 4)
        self.until_saved(100)
        self.full_disk()
        client.ask("set", "Zeny", 200)
        self.store(2)
        client.logout()
        self.servers.wait_log("map-server", "logged off")
        time.sleep(1)
        self.assertEqual((self.items(), self.saved()[0]), ((6, 4), 100))
        self.client = client = Client(self.servers, create=False)
        self.assertEqual(client.until(lambda a: a[0] >= 0, "stack", 501)[1], 4)
        self.assertEqual(client.ask("vitals")[3], 200)
        self.store(-5)  # one more than the database has
        self.assertEqual(client.ask("stack", 501)[1], 9)
        self.room_again()
        client.chat("@away on")
        self.until_items(9, 1)
        self.assertEqual(self.saved()[0], 200)

    def test_an_achievement_the_disk_refused(self):
        client = self.client
        client.ask("set", "Zeny", 100)
        client.chat("@away on")
        self.until_saved(100)
        self.full_disk()
        client.ask("achieve", ACHIEVEMENT)
        client.chat("@away on")
        self.until_refused()
        self.assertEqual(self.achieved(), [])
        self.room_again()
        client.chat("@away on")
        deadline = time.monotonic() + 5
        while self.achieved() != [(ACHIEVEMENT,)]:
            self.assertLess(time.monotonic(), deadline, "the achievement is not saved")
            time.sleep(0.1)

    def test_what_the_disk_refused_is_written_at_the_stop(self):
        """Nobody plays any more when there is room."""
        client = self.client
        client.ask("item", 501, 10)
        self.store(4)
        self.until_items(6, 4)
        self.full_disk()
        self.store(2)
        client.logout()
        self.servers.wait_log("map-server", "logged off")
        self.servers.stop("map-server")
        self.assertEqual(self.items(), (6, 4))
        self.room_again()
        self.servers.stop("char-server")
        self.assertEqual(self.items(), (4, 6))
        self.assertEqual(self.saved()[2], 0)

    def test_the_last_save_behind_a_load_that_waits(self):
        """The database is another program's while something is loaded: the map server saves all the same, and goes."""
        client = self.client
        self.refused_deposit()
        db = self.locked()
        client.ask("storage2", 1)
        client.ask("set", "Zeny", 300)
        self.servers.wait_log("char-server", "database is locked")
        self.servers.stop("map-server")
        time.sleep(22)  # it tries for 10 s each time
        db.close()
        self.servers.wait_log("char-server", "has disconnected", 60)
        self.assertEqual((self.items(), self.saved()[0]), ((4, 6), 300))

    def test_many_saves_behind_a_load_that_waits(self):
        """More than the char-server's buffer had room for."""
        client = self.client
        self.refused_deposit()
        db = self.locked()
        client.ask("storage2", 1)
        for zeny in range(300, 310):
            client.ask("set", "Zeny", zeny)
            client.ask("set", "QUEST_STEP", zeny)
            client.chat("@away on")
        client.logout()
        time.sleep(35)
        db.close()
        self.until_saved(309, 30)
        self.until_steps([("QUEST_STEP", 309)])
        self.assertEqual(self.items(), (4, 6))
        self.assertNotIn("has disconnected", self.servers.log("char-server"))

    def test_a_refused_save_does_not_undo_what_happened_since(self):
        """A smaller change still finds room: who was expelled from a party stays out of it."""
        client = self.client
        client.ask("level", 7, 50, 1)
        client.organize("Solos")
        client.until(lambda a: a[0] > 0, "party")
        other = Client(self.servers, user="second", name="Other")
        client.ask("join", other.char)
        other.until(lambda a: a[0] > 0, "party")
        self.full_disk()
        other.ask("set", "Zeny", 500)
        other.logout()
        self.until_refused()
        client.expel(other.account, "Other")
        time.sleep(1)
        other_party = "SELECT party_id, zeny FROM `char` WHERE name = 'Other'"
        self.assertEqual(self.servers.sql(other_party), [(0, 0)])
        self.room_again()
        client.chat("@away on")
        deadline = time.monotonic() + 5
        while self.servers.sql(other_party)[0][1] != 500:
            self.assertLess(time.monotonic(), deadline, "the last save is not written")
            time.sleep(0.1)
        self.assertEqual(self.servers.sql(other_party), [(0, 500)])

    def refused_deposit(self):
        """There is room again, but nothing has been saved since."""
        self.client.ask("item", 501, 10)
        self.store(4)
        self.until_items(6, 4)
        self.full_disk()
        self.store(2)
        self.until_refused()
        self.room_again()

    def locked(self):
        """Another program has the database until this is closed."""
        db = sqlite3.connect(self.servers.db, timeout=10, isolation_level=None)
        db.execute("BEGIN IMMEDIATE")
        self.addCleanup(db.close)
        return db

    def store(self, amount):
        """So many potions into the storage, or out of it."""
        client = self.client
        client.ask("storage")
        place, had = client.ask("stack", 501)
        if amount > 0:
            client.store(place, amount)
        else:
            client.take_back(0, -amount)
        client.until(lambda a: a[1] == had - amount, "stack", 501)
        client.close_storage()

    def items(self):
        """How many potions the database has: in the inventory, in the storage."""
        return tuple(self.servers.sql(f"SELECT COALESCE(SUM(amount), 0) FROM {table} WHERE nameid = 501")[0][0]
                     for table in ("inventory", "storage"))

    def until_items(self, inventory, storage):
        deadline = time.monotonic() + 5
        while self.items() != (inventory, storage):
            self.assertLess(time.monotonic(), deadline, f"{self.items()} saved, not {(inventory, storage)}")
            time.sleep(0.1)

    def achieved(self):
        return self.servers.sql("SELECT id FROM achievement WHERE id = ? AND completed IS NOT NULL", ACHIEVEMENT)

    def until_refused(self):
        """One more save since the disk was full."""
        deadline = time.monotonic() + 10
        while self.refusals() == self.refused:
            self.assertLess(time.monotonic(), deadline, "no save was refused")
            time.sleep(0.1)

    def refusals(self):
        return self.servers.log("char-server").count("FOREIGN KEY constraint failed")

    def until_steps(self, steps):
        deadline = time.monotonic() + 5
        while self.steps() != steps:
            self.assertLess(time.monotonic(), deadline, f"{self.steps()} saved, not {steps}")
            time.sleep(0.1)

    def steps(self):
        return self.servers.sql("SELECT key, value FROM char_reg_num WHERE key LIKE 'QUEST\\_%' ESCAPE '\\'")

    def full_disk(self):
        """No COMMIT with a change to one of these goes through."""
        self.refused = self.refusals()
        changes = [("UPDATE OF zeny", "char"), ("INSERT", "char_reg_num"),
                   *((change, table) for change in ("INSERT", "UPDATE", "DELETE") for table in ("inventory", "storage", "achievement"))]
        with sqlite3.connect(self.servers.db, timeout=10) as db:
            db.execute("CREATE TABLE full_disk (id INTEGER REFERENCES `char` (`char_id`) DEFERRABLE INITIALLY DEFERRED)")
            for i, (change, table) in enumerate(changes):
                db.execute(f"CREATE TRIGGER full_disk_{i} AFTER {change} ON `{table}` BEGIN INSERT INTO full_disk VALUES (-1); END")
        db.close()

    def room_again(self):
        with sqlite3.connect(self.servers.db, timeout=10) as db:
            for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND name LIKE 'full_disk%'").fetchall():
                db.execute(f"DROP TRIGGER {name}")
            db.execute("DROP TABLE full_disk")
        db.close()

    def until_saved(self, zeny, timeout=5):
        deadline = time.monotonic() + timeout
        while self.saved()[0] != zeny:
            self.assertLess(time.monotonic(), deadline, f"{self.saved()[0]} zeny saved, not {zeny}")
            time.sleep(0.1)

    def test_a_clean_stop_leaves_one_file(self):
        self.assertEqual(set(self.servers.stop().values()), {0})
        self.assertEqual([p.name for p in self.servers.db.parent.iterdir()], ["ragnarok.db"])


if __name__ == "__main__":
    unittest.main()
