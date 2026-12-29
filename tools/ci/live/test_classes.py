"""Every job there is in the era: a character can become it, and has all of its skills."""
import re
import unittest

from client import Client
from servers import ERA, ROOT, Servers

DB = ROOT / "db" / {"renewal": "re", "classic": "pre-re"}[ERA]
TOP = {"renewal": 200, "classic": 99}[ERA]  # some skills want a base level
WOMEN = {"Dancer", "Gypsy", "Baby_Dancer", "Wanderer", "Wanderer_T", "Baby_Wanderer", "Trouvere", "Oboro", "Baby_Oboro", "Shiranui"}
OUTSIDE = {"Gangsi", "Death_Knight", "Dark_Collector"}  # never finished by anybody: no way into them, no skills
MOUNTED = re.compile(r"\w*2")  # Knight2 is a Knight on a Peco: nobody becomes one


def jobs():
    """The job ids by name, as src/common/mmo.hpp counts them."""
    listed = re.search(r"enum e_job \{(.*?)\};", (ROOT / "src/common/mmo.hpp").read_text(), re.S)[1]
    ids, number = {}, -1
    for name, given in re.findall(r"JOB_(\w+)\s*(?:=\s*(\d+))?\s*,", listed):
        number = int(given) if given else number + 1
        ids[name.replace("_", "").lower()] = number
    return ids


def skill_ids():
    """The skills a job has for good, by name: not the wedding ones, a Soul Linker's, the ones of a finished
    Star Gladiator or the buying store's, which has a quest of its own."""
    ids = {}
    for entry in re.split(r"^  - Id: ", (DB / "skill_db.yml").read_text(), flags=re.M)[1:]:
        if not re.search(r"^      Is(Wedding|Spirit): true", entry, re.M):
            ids[re.search(r"^    Name: (\w+)", entry, re.M)[1]] = int(entry.split()[0])
    for name in ("SG_DEVIL", "SJ_PURIFY", "ALL_BUYING_STORE"):
        ids.pop(name, None)
    return ids


def trees():
    """Each job's own skills, by name."""
    own = {}
    for entry in re.split(r"^  - Job: ", (DB / "skill_tree.yml").read_text(), flags=re.M)[1:]:
        own[entry.split()[0]] = re.findall(r"^      - Name: (\w+)", entry, re.M)
    return own


class Classes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = cls.enterClassContext(Servers(battle="population_engine_enable: off\n"))

    def test_every_job_has_its_skills(self):
        ids, skills, own = jobs(), skill_ids(), trees()
        self.assertGreater(len(own), 60)
        self.assertGreater(len(skills), 400)
        for user, name, sex in (("player", "Adam", 1), ("second", "Eve of Prontera", 0)):
            client = Client(self.servers, user, name, sex=sex)
            for job, names in own.items():
                if job in OUTSIDE or MOUNTED.fullmatch(job) or (job in WOMEN) != (sex == 0):
                    continue
                with self.subTest(job=job):
                    number = ids[job.replace("_", "").lower()]
                    client.ask("level", 0, 99)
                    client.ask("level", number, TOP, "skills")
                    client.ask("platinum")
                    now, *has = client.ask("skills")
                    self.assertEqual(now, number)
                    self.assertEqual([skill for skill in names if skill in skills and skills[skill] not in has], [])
        self.assertEqual(self.servers.problems(), [])
