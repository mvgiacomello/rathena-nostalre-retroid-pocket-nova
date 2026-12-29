"""Companions: the recruiter sends them, they fight for their player, die, get up, and are there after a restart."""
import time
import unittest

from client import Client
from servers import Servers

SWORD_LINE, PRIEST_LINE = {1, 7, 14, 4008, 4015, 4054, 4060, 4066, 4073}, {4, 8, 4009, 4057, 4063}
ENGINE = "population_engine_enable: on\npopulation_engine_companion_revive_ms: 4000\n"
DAMAGE, TANK, HEALER = 3, 1, 2  # the recruiter's menu


class Member:
    def __init__(self, words):
        self.id, self.name, self.job, self.level, self.hp, self.map, self.x, self.y = words


def members(client):
    words = client.ask("party")[1:]
    return [Member(words[i:i + 8]) for i in range(0, len(words), 8)]


def wait_members(client, count, timeout=25):
    deadline = time.monotonic() + timeout
    while len(found := [m for m in members(client) if m.map != "offline"]) != count:
        if time.monotonic() > deadline:
            raise AssertionError(f"{len(found)} companions, not {count}: {[m.name for m in found]}")
        time.sleep(0.3)
    return found


def recruit(client, choice):
    if client.ask("where")[0] != "prontera":
        client.warp("prontera", 150, 189)
    before = members(client)
    recruiter = client.ask("npc", "CompanionRecruiter")[0]
    client.click(recruiter)
    time.sleep(0.4)
    client.next(recruiter)
    time.sleep(0.4)
    client.choose(recruiter, choice)
    time.sleep(0.4)
    client.end_dialog(recruiter)
    known = {m.id for m in before}
    return next(m for m in wait_members(client, len(before) + 1) if m.id not in known)


class Companions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = cls.enterClassContext(Servers(battle=ENGINE))
        cls.number = 0

    def player(self, level=90):
        """A fresh character for each test: the account's last one makes room."""
        type(self).number += 1
        self.old_problems = len(self.servers.problems())
        self.name = f"Hero {'ABCDEFGHIJKLMNOP'[self.number - 1]}"
        while self.servers.clients:
            self.servers.clients.pop().quit()
        client = Client(self.servers, "player", self.name, slot=self.number - 1)
        client.ask("level", 7, level)
        client.ask("stats", 90)
        client.ask("heal")
        client.warp("prontera", 150, 189)
        self.addCleanup(self.assert_no_problems)
        return client

    def back(self):
        return Client(self.servers, "player", self.name, create=False, slot=self.number - 1)

    def assert_no_problems(self):
        self.assertEqual(self.servers.problems()[self.old_problems:], [])

    def test_the_recruiter_can_be_reached(self):
        client = self.player()
        for x in range(145, 150):
            for y in range(188, 193):
                self.assertEqual(client.ask("walkable", "prontera", x, y), [1], (x, y))

    def test_one_of_each_role(self):
        client = self.player()
        self.assertEqual(client.ask("party"), [0])
        self.assertIn(recruit(client, TANK).job, SWORD_LINE)
        self.assertIn(recruit(client, HEALER).job, PRIEST_LINE)
        hitter = recruit(client, DAMAGE)
        self.assertNotIn(hitter.job, PRIEST_LINE)
        self.assertTrue(all(abs(m.level - 90) <= 10 for m in members(client)))
        self.assertEqual(client.ask("companions"), [3])

    def test_a_beginner_gets_one_of_a_first_class(self):
        client = self.player(level=12)
        tank = recruit(client, TANK)
        self.assertEqual((tank.job, tank.level), (1, 12))

    def test_the_tank_takes_a_monster_off_its_player(self):
        client = self.player()
        tank = recruit(client, TANK)
        client.warp("prt_fild08", 170, 200)
        wait_members(client, 1)
        mob = client.ask("monster", 1149, 2, 900000)[0]
        client.ask("sick", mob)
        client.until(lambda m: m[0] == tank.id, "mob", mob)
        # it stuns and throws the monster about too, which then has no target for a moment: never the player, though
        targets = [client.ask("mob", mob)[0] for _ in range(40) if not time.sleep(0.2)]
        self.assertIn(tank.id, targets)
        self.assertNotIn(client.account, targets)

    def test_they_fight_an_mvp(self):
        client = self.player()
        tank, hitter = recruit(client, TANK), recruit(client, DAMAGE)
        client.warp("prt_fild08", 170, 200)
        wait_members(client, 2)
        mvp = client.ask("monster", 1039, 3, 2000000)[0]  # Baphomet
        client.ask("sick", mvp)
        client.until(lambda m: m[0] == tank.id, "mob", mvp)
        full = client.ask("mob", mvp)[1]
        client.until(lambda m: m[1] < full or m[1] == 0, "mob", mvp, timeout=30)

    def test_the_healer_heals(self):
        client = self.player()
        recruit(client, HEALER)
        client.ask("hurt", 70)
        low = client.ask("vitals")[0]
        client.until(lambda v: v[0] > low * 1.5, "vitals", timeout=30)

    def test_a_dead_one_gets_up(self):
        client = self.player()
        tank = recruit(client, TANK)
        client.ask("kill", tank.id)
        client.until(lambda p: p[5] == 0, "party", timeout=5)
        client.until(lambda p: p[5] > 0, "party")
        self.assertEqual([m.id for m in members(client)], [tank.id])

    def test_they_stand_down_while_away(self):
        client = self.player()
        recruit(client, DAMAGE)
        client.warp("prt_fild08", 170, 200)
        wait_members(client, 1)
        client.chat("@away on")
        time.sleep(1)
        mob = client.ask("monster", 1002, 2, 50000)[0]
        time.sleep(4)
        self.assertEqual(client.ask("mob", mob)[1], 50000)

    def test_they_are_back_after_a_logout_and_a_restart(self):
        client = self.player()
        recruit(client, TANK)
        recruit(client, HEALER)
        who = sorted((m.name, m.job, m.level) for m in members(client))
        client.quit()
        client = self.back()
        self.assertEqual(sorted((m.name, m.job, m.level) for m in wait_members(client, 2)), who)
        time.sleep(3)
        self.assertEqual(len(members(client)), 2)  # nobody twice
        self.assertEqual(set(self.servers.stop().values()), {0})
        self.servers.start()
        self.old_problems = 0  # new logs
        client = self.back()
        self.assertEqual(sorted((m.name, m.job, m.level) for m in wait_members(client, 2)), who)

    def test_one_told_to_go_stays_away(self):
        client = self.player()
        tank, healer = recruit(client, TANK), recruit(client, HEALER)
        client.whisper(tank.name, "bye")
        wait_members(client, 1)
        client.expel(healer.id, healer.name)
        client.until(lambda p: len(p) == 1, "party")
        client.quit()
        client = self.back()
        time.sleep(4)
        self.assertEqual((members(client), client.ask("companions")), ([], [0]))

    def test_the_recruiter_sends_them_home(self):
        client = self.player()
        recruit(client, TANK)
        recruiter = client.ask("npc", "CompanionRecruiter")[0]
        client.click(recruiter)
        time.sleep(0.4)
        client.next(recruiter)
        time.sleep(0.4)
        client.choose(recruiter, 4)
        time.sleep(0.4)
        client.end_dialog(recruiter)
        client.until(lambda p: len(p) == 1, "party")
        self.assertEqual(client.ask("companions"), [0])

    def test_leaving_the_party_ends_it(self):
        client = self.player()
        recruit(client, TANK)
        client.leave_party()
        client.until(lambda p: p[0] == 0, "party")
        client.until(lambda c: c == [0], "companions")

    def test_they_grow_with_their_player(self):
        client = self.player(level=50)
        name = recruit(client, TANK).name
        client.ask("level", 7, 80)
        tank = client.until(lambda p: len(p) > 4 and p[4] >= 75, "party", timeout=15)
        self.assertEqual((tank[2], tank[3]), (name, 14))

    def test_into_an_instance_and_out_again(self):
        client = self.player(level=99)
        tank = recruit(client, TANK)
        client.warp("e_tower", 81, 102)
        stone = client.ask("npc", "Tower Protection Stone")[0]
        for choice in (1, 2):
            client.click(stone)
            time.sleep(0.5)
            client.next(stone)
            time.sleep(0.4)
            client.choose(stone, choice)
            time.sleep(1.5)
            client.end_dialog(stone)
        inside = client.until(lambda w: "#" in str(w[0]), "where")[0]
        client.until(lambda p: p[6] == inside, "party")
        maps = [m.map for m in members(client)]
        self.assertEqual(maps, [inside])
        client.ask("end_instance")
        outside = client.until(lambda w: "#" not in str(w[0]), "where", timeout=40)[0]
        after = client.until(lambda p: len(p) > 6 and p[6] == outside, "party")
        self.assertEqual(after[2], tank.name)
        self.assertGreater(after[5], 0)

    def test_one_met_in_the_field_joins_and_comes_back(self):
        client = self.player(level=60)
        client.ask("level", 7, 60, "skills")  # Basic Skill, to make a party
        client.organize("Field Party")
        client.until(lambda p: p[0] != 0, "party")
        client.warp("prt_fild08", 170, 200)
        shell = client.until(lambda s: s[0] != 0, "shell", timeout=60)
        client.invite(shell[1])
        joined = wait_members(client, 1)[0]
        self.assertEqual(joined.name, shell[1])
        client.quit()
        self.assertEqual(wait_members(self.back(), 1)[0].name, shell[1])


class Off(unittest.TestCase):
    def test_nobody_comes_with_the_engine_off(self):
        with Servers(battle="population_engine_enable: off\n") as servers:
            client = Client(servers, "player", "Lonely")
            client.warp("prontera", 150, 189)
            recruiter = client.ask("npc", "CompanionRecruiter")[0]
            client.click(recruiter)
            client.wait_seen("nobody around to join you")
            client.end_dialog(recruiter)
            self.assertEqual(client.ask("companions"), [0])
            self.assertEqual(servers.problems(), [])
