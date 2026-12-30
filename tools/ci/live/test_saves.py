"""What the player did is in the database whatever stops the servers, and in whatever order."""
import signal
import sqlite3
import time
import unittest

from client import Client
from servers import Servers


class Saves(unittest.TestCase):
    def setUp(self):
        self.servers = self.enterContext(Servers(battle="population_engine_enable: off\n"))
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

    def until_steps(self, steps):
        deadline = time.monotonic() + 5
        while self.steps() != steps:
            self.assertLess(time.monotonic(), deadline, f"{self.steps()} saved, not {steps}")
            time.sleep(0.1)

    def steps(self):
        return self.servers.sql("SELECT key, value FROM char_reg_num WHERE key LIKE 'QUEST\\_%' ESCAPE '\\'")

    def full_disk(self):
        with sqlite3.connect(self.servers.db, timeout=10) as db:
            db.executescript("""CREATE TABLE full_disk (id INTEGER REFERENCES `char` (`char_id`) DEFERRABLE INITIALLY DEFERRED);
                CREATE TRIGGER full_disk AFTER UPDATE OF zeny ON `char` BEGIN INSERT INTO full_disk VALUES (-1); END;
                CREATE TRIGGER full_disk_too AFTER INSERT ON char_reg_num BEGIN INSERT INTO full_disk VALUES (-1); END;""")
        db.close()

    def room_again(self):
        with sqlite3.connect(self.servers.db, timeout=10) as db:
            db.executescript("DROP TRIGGER full_disk; DROP TRIGGER full_disk_too; DROP TABLE full_disk;")
        db.close()

    def until_saved(self, zeny):
        deadline = time.monotonic() + 5
        while self.saved()[0] != zeny:
            self.assertLess(time.monotonic(), deadline, f"{self.saved()[0]} zeny saved, not {zeny}")
            time.sleep(0.1)

    def test_a_clean_stop_leaves_one_file(self):
        self.assertEqual(set(self.servers.stop().values()), {0})
        self.assertEqual([p.name for p in self.servers.db.parent.iterdir()], ["ragnarok.db"])


if __name__ == "__main__":
    unittest.main()
