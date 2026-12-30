"""Companions: the recruiter sends them, they fight for their player, die, get up, and are there after a restart."""
import sqlite3
import time
import unittest

from client import Client
from servers import ERA, Servers

SWORD_LINE, PRIEST_LINE = {1, 7, 14, 4008, 4015, 4054, 4060, 4066, 4073}, {4, 8, 4009, 4057, 4063}
ENGINE = "population_engine_enable: on\npopulation_engine_companion_revive_ms: 4000\n"
NPC_WEAPONBRAKER, ST_FULLSTRIP = 343, 476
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
    client.talk(recruiter, choice)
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
        self.name = f"Hero {'ABCDEFGHIJKLMNOPQRSTUVWXYZ'[self.number - 1]}"
        account, slot = divmod(self.number - 1, 15)  # as many as one account has
        self.place = {"user": ("player", "second")[account], "slot": slot}
        while self.servers.clients:
            self.servers.clients.pop().quit()
        client = Client(self.servers, name=self.name, **self.place)
        client.ask("level", 7, level)
        client.ask("stats", 90)
        client.ask("heal")
        client.warp("prontera", 150, 189)
        self.addCleanup(self.assert_no_problems)
        return client

    def back(self):
        return Client(self.servers, name=self.name, create=False, **self.place)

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
        tank = recruit(client, TANK)
        recruit(client, DAMAGE)
        client.warp("prt_fild08", 170, 200)
        wait_members(client, 2)
        mvp = client.ask("monster", 1159, 3, 2000000)[0]  # Phreeoni
        client.ask("sick", mvp)
        held = hurt = False
        deadline = time.monotonic() + 30
        while not (held and hurt):  # not at one time: it may be stunned, or have killed somebody by then
            self.assertLess(time.monotonic(), deadline, (held, hurt))
            target, hp = client.ask("mob", mvp)[:2]
            held, hurt = held or target == tank.id, hurt or hp < 2000000

    def test_nothing_takes_its_weapon_away(self):
        """Bloody Knight breaks weapons, Moonlight Flower strips them: a player repairs theirs and puts it on again."""
        client = self.player()
        tank = recruit(client, TANK)
        weapon = client.ask("about", tank.id)[-2]
        self.assertGreater(weapon, 0)  # -1: none
        mob = client.ask("monster", 1002, 2, 900000)[0]
        for _ in range(25):
            for skill, level in ((NPC_WEAPONBRAKER, 10), (ST_FULLSTRIP, 5)):
                client.ask("cast", mob, skill, level, tank.id)
                time.sleep(0.4)
        self.assertEqual(client.ask("about", tank.id)[-2], weapon)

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

    def rename_saved(self, old, new):
        """As if somebody had come by the companion's name while its player was away."""
        with sqlite3.connect(self.servers.db, timeout=10) as db:
            changed = db.execute("UPDATE char_reg_str SET value = replace(value, ?, ?) WHERE key = 'POP_COMPANION$'",
                                 (f"|{old}", f"|{new}")).rowcount
        db.close()
        self.assertGreater(changed, 0)

    def test_its_name_is_its_own_when_it_is_back(self):
        """A whisper went to the other one of that name."""
        client = self.player()
        tank = recruit(client, TANK)
        client.warp("prt_fild08", 170, 200)
        wait_members(client, 1)
        client.until(lambda s: len(s) > 2, "shells", timeout=60)
        crowd = next(client.ask("shellname", s)[0] for s in client.ask("shells")[:-1] if s != tank.id)
        client.quit()
        self.rename_saved(tank.name, crowd)
        client = self.back()
        back = wait_members(client, 1)[0]
        self.assertEqual((back.name, client.ask("named", crowd)), (crowd, [back.id, 0]))
        client.whisper(crowd, "bye")
        wait_members(client, 0)

    def test_a_name_a_player_has_by_now_is_not_taken(self):
        client = self.player()
        tank = recruit(client, TANK)
        client.quit()
        self.rename_saved(tank.name, self.name)
        back = wait_members(self.back(), 1)[0]
        self.assertNotIn(back.name, (self.name, ""))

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
        client.talk(recruiter, 4)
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
            client.talk(stone, choice)
            time.sleep(1)
        inside = client.until(lambda w: "#" in str(w[0]), "where")[0]
        client.until(lambda p: p[6] == inside, "party")
        maps = [m.map for m in members(client)]
        self.assertEqual(maps, [inside])
        client.ask("end_instance")
        outside = client.until(lambda w: "#" not in str(w[0]), "where", timeout=40)[0]
        after = client.until(lambda p: len(p) > 6 and p[6] == outside, "party")
        self.assertEqual(after[2], tank.name)
        self.assertGreater(after[5], 0)

    def test_a_warp_of_the_whole_party_loses_nobody(self):
        """A shell has no client to finish a warp: these took it off the map for good."""
        client = self.player()
        tank = recruit(client, TANK)
        client.ask("command", f"@partyrecall {client.ask('partyname')[0]}")
        client.ask("warpparty", "geffen", 119, 60)
        for place in ("geffen", "prt_fild08"):
            client.until(lambda p: len(p) > 6 and p[6] == place, "party")
            self.assertEqual([m.id for m in members(client)], [tank.id])
            client.warp("prt_fild08", 170, 200)

    def test_they_wait_outside_a_battleground(self):
        client = self.player()
        tank = recruit(client, TANK)
        client.warp("bat_a01", 50, 370)
        client.until(lambda p: len(p) == 1, "party")
        self.assertEqual(client.ask("companions"), [1])
        client.warp("prontera", 150, 189)
        self.assertEqual(wait_members(client, 1)[0].name, tank.name)

    def test_they_are_back_when_their_player_logs_out_in_an_instance(self):
        client = self.player(level=99)
        tank = recruit(client, TANK)
        client.warp("e_tower", 81, 102)
        stone = client.ask("npc", "Tower Protection Stone")[0]
        for choice in (1, 2):
            client.talk(stone, choice)
            time.sleep(1)
        inside = client.until(lambda w: "#" in str(w[0]), "where")[0]
        client.until(lambda p: p[6] == inside, "party")
        client.quit()
        client = self.back()
        self.assertEqual(wait_members(client, 1)[0].name, tank.name)

    def test_far_past_their_class_they_settle(self):
        """Not made again and again for a level their class cannot reach."""
        client = self.player()
        recruit(client, TANK)
        client.ask("level", 4252 if ERA == "renewal" else 4008, 250 if ERA == "renewal" else 99)
        time.sleep(8)
        first = wait_members(client, 1)[0]
        time.sleep(4)
        self.assertEqual([m.id for m in members(client)], [first.id])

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
            client.talk(recruiter)
            client.wait_seen("nobody around to join you")
            self.assertEqual(client.ask("companions"), [0])
            self.assertEqual(servers.problems(), [])
