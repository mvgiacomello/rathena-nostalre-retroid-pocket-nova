"""The three servers of one build for a test: a copy of this checkout's data, a fresh database, free ports, their own logs."""
import os
import pathlib
import random
import shutil
import signal
import socket
import sqlite3
import subprocess
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
ERA = os.environ.get("NOSTALRE_ERA", "renewal")
BIN = pathlib.Path(os.environ.get("NOSTALRE_BIN", ROOT / "build" / f"nostalre-{ERA}" / "bin"))
START_TIMEOUT = 240  # the map server reads every NPC and monster; a loaded machine is slow
STOP_TIMEOUT = 40

READY = {"login-server": "The login-server is ready", "char-server": "The char-server is ready",
         "map-server": "Map-server connected to char-server"}


def free_ports(count):
    held = []
    for port in random.sample(range(20000, 32000), 200):
        try:
            held.append(socket.create_server(("127.0.0.1", port)))
        except OSError:
            continue
        if len(held) == count:
            break
    ports = [s.getsockname()[1] for s in held]
    for s in held:
        s.close()
    return ports


class Servers:
    def __init__(self, battle="", npcs=()):
        self.work = pathlib.Path(tempfile.mkdtemp(prefix="nostalre-live-"))
        self.data = self.work / "server"
        self.db = self.work / "db" / "ragnarok.db"
        self.ports = dict(zip(READY, free_ports(3)))
        self.processes = {}
        self.clients = []  # closed with the servers
        self.data.mkdir()
        self.db.parent.mkdir()
        # new files too: a test runs before its commit
        files = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "conf", "db", "npc"],
                               cwd=ROOT, check=True, capture_output=True).stdout.split(b"\0")
        for name in filter(None, files):
            source, target = ROOT / os.fsdecode(name), self.data / os.fsdecode(name)
            if source.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
        for folder in ("conf", "conf/msg_conf", "db"):
            if not (self.data / folder / "import").exists():
                shutil.copytree(self.data / folder / "import-tmpl", self.data / folder / "import")
        schema = subprocess.run(["python3", "-I", ROOT / "tools/mysql2sqlite.py", *(ROOT / "sql-files" / f"{name}.sql" for name in
                                ("main", "logs", "web", "roulette_default_data"))], check=True, capture_output=True, text=True).stdout
        with sqlite3.connect(self.db) as db:
            db.executescript(schema)
            for name, group in (("player", 0), ("second", 0), ("gm", 99)):
                db.execute("INSERT INTO login (userid, user_pass, sex, email, group_id) VALUES (?, 'test', 'M', 'a@a.com', ?)", (name, group))
        db.close()
        login, char, map_ = self.ports.values()
        self.conf("login_conf.txt", f"login_port: {login}\n")
        self.conf("char_conf.txt", f"login_port: {login}\nchar_port: {char}\n")
        self.conf("map_conf.txt", f"char_port: {char}\nmap_port: {map_}\nnpc: npc/live_helper.txt\n")
        with open(self.data / "npc" / "nostalre_off.conf", "a") as out:  # where the app puts the ones its player turns on
            out.writelines(f"npc: {npc}\n" for npc in npcs)
        self.conf("battle_conf.txt", battle)
        shutil.copyfile(pathlib.Path(__file__).with_name("helper.txt"), self.data / "npc" / "live_helper.txt")

    def conf(self, name, text):
        with open(self.data / "conf" / "import" / name, "a") as out:
            out.write("\n" + text)

    def start(self, *names):
        for name in names or READY:
            log = self.log_path(name)
            log.write_bytes(b"")
            with open(log, "wb") as out:
                # by name through the PATH: given a path, a server changes into the program's folder
                self.processes[name] = subprocess.Popen(
                    [name], cwd=self.data, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                    env={**os.environ, "RA_SQLITE_DIR": str(self.db.parent), "PATH": f"{BIN}:{os.environ['PATH']}"})
            self.wait_log(name, READY[name], START_TIMEOUT)
        return self

    def log_path(self, name):
        return self.work / f"{name}.log"

    def log(self, name="map-server"):
        return self.log_path(name).read_text(errors="replace")

    def wait_log(self, name, text, timeout=20):
        deadline = time.monotonic() + timeout
        while text not in self.log(name):
            process = self.processes.get(name)
            if process is not None and process.poll() is not None:
                raise AssertionError(f"{name} ended with {process.returncode}:\n{self.log(name)[-3000:]}")
            if time.monotonic() > deadline:
                raise AssertionError(f"{name} did not print {text!r} in {timeout} s:\n{self.log(name)[-3000:]}")
            time.sleep(0.1)

    def signal(self, name, sig=signal.SIGTERM):
        self.processes[name].send_signal(sig)

    def ended(self, name):
        process = self.processes.pop(name)
        try:
            return process.wait(STOP_TIMEOUT)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            return "killed: it did not stop by itself"

    def stop(self, *names):
        """As the app does: map, char, login, each gone before the next."""
        codes = {}
        for name in names or [n for n in reversed(READY) if n in self.processes]:
            self.signal(name)
            codes[name] = self.ended(name)
        return codes

    def sql(self, query, *args):
        db = sqlite3.connect(self.db, timeout=10)
        try:
            return db.execute(query, args).fetchall()
        finally:
            db.close()

    def problems(self, name="map-server"):
        lines = self.log(name).splitlines()
        return [line + " " + following for line, following in zip(lines, lines[1:] + [""])
                if any(k in line for k in ("[Error]:", "[Warning]:", "[Fatal Error]:", "[SQL]: DB error", "[SQL]: Failed"))
                and "Using the default user/password" not in line and "with root privileges" not in line]

    def close(self):
        for client in self.clients:
            client.logout()
        for name in list(self.processes):
            self.processes[name].kill()
            self.ended(name)
        if os.environ.get("NOSTALRE_KEEP"):
            print(f"kept: {self.work}")
        else:
            shutil.rmtree(self.work, ignore_errors=True)

    def __enter__(self):
        try:
            return self.start()
        except BaseException:
            self.close()
            raise

    def __exit__(self, kind, *_):
        if kind is not None:
            print(f"map-server's last lines:\n{self.log()[-2500:]}")
        self.close()
