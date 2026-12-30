"""A player with no game: it logs in, makes a character and sends a client's packets (PACKETVER 20250716). It reads nothing
back but bytes to search; what the server made of it is asked of the helper NPC (helper.txt), which answers in the log."""
import re
import socket
import struct
import threading
import time


def text(value, size):
    return value.encode()[:size - 1].ljust(size, b"\0")


def _recv(sock, size):
    data = b""
    while len(data) < size:
        got = sock.recv(size - len(data))
        if not got:
            raise AssertionError(f"the server closed the connection after {data!r}")
        data += got
    return data


class Client:
    asked = 0

    def __init__(self, servers, user="player", name="Solo", job=0, create=True, slot=0, sex=1):
        self.servers, self.name = servers, name
        login = socket.create_connection(("127.0.0.1", servers.ports["login-server"]), 10)
        login.sendall(struct.pack("<HI24s24sB", 0x64, 0, text(user, 24), text("test", 24), 0))
        kind, size = struct.unpack("<HH", _recv(login, 4))
        if kind != 0xac4:
            raise AssertionError(f"login refused: {kind:#x}")
        id1, self.account, id2 = struct.unpack_from("<III", _recv(login, size - 4))
        login.close()

        char = socket.create_connection(("127.0.0.1", servers.ports["char-server"]), 10)
        char.sendall(struct.pack("<HIIIHB", 0x65, self.account, id1, id2, 0, 1))
        _recv(char, 4)
        time.sleep(0.5)  # the character list
        if create:
            char.sendall(struct.pack("<H24sBHHIB", 0xa39, text(name, 24), slot, 1, 1, job, sex))
            time.sleep(0.5)
        char.sendall(struct.pack("<HB", 0x66, slot))
        seen, deadline = b"", time.monotonic() + 10
        char.settimeout(1)
        pattern = re.compile(rb"\xc5\x0a(.{4})([a-z0-9_@-]+\.gat\0.{0,15})", re.S)
        while not (zone := pattern.search(seen)):
            if time.monotonic() > deadline:
                raise AssertionError(f"no map server for {name}: {seen[-80:]!r}")
            try:
                seen += char.recv(65536)
            except socket.timeout:
                pass
        self.char = struct.unpack("<I", zone[1])[0]
        self.start_map = zone[2].split(b".gat")[0].decode()
        char.close()

        self.sock = socket.create_connection(("127.0.0.1", servers.ports["map-server"]), 10)
        servers.clients.append(self)
        self.seen = b""  # the last of the bytes the server sent
        self.got = 0  # and how many there were
        self.lock = threading.Lock()
        self.reading = threading.Lock()
        self.open = True
        self.send(struct.pack("<HIIIIIB", 0x436, self.account, self.char, id1, 1, 0, 1))
        _recv(self.sock, 6)  # it takes this packet only on its own: nothing more before its answer
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._loaded, daemon=True).start()
        self.ask("ping")

    def send(self, data):
        with self.lock:
            self.sock.sendall(data)

    def _read(self):
        try:
            while data := self.sock.recv(65536):
                with self.reading:
                    self.seen = (self.seen + data)[-1 << 20:]
                    self.got += len(data)
        except OSError:
            pass
        self.open = False

    def _loaded(self):
        """"The map is loaded", over and over: it does nothing when it is not waited for."""
        try:
            while self.open:
                self.send(struct.pack("<H", 0x7d) + struct.pack("<HI", 0x360, int(time.monotonic() * 1000) & 0xffffffff))
                time.sleep(0.4)
        except OSError:
            pass

    # what a player does
    def chat(self, message):
        line = f"{self.name} : {message}".encode() + b"\0"
        self.send(struct.pack("<HH", 0xf3, 4 + len(line)) + line)

    def whisper(self, to, message):
        line = message.encode() + b"\0"
        self.send(struct.pack("<HH24s", 0x96, 28 + len(line), text(to, 24)) + line)

    def walk(self, x, y):
        self.send(struct.pack("<H", 0x35f) + bytes([x >> 2, (x & 3) << 6 | y >> 4, (y & 15) << 4]))

    def attack(self, target):
        self.send(struct.pack("<HIB", 0x437, target, 7))

    def sit(self):
        self.send(struct.pack("<HIB", 0x437, 0, 2))

    def skill(self, skill, level, target):
        self.send(struct.pack("<HHHI", 0x438, level, skill, target))

    def hatch(self, egg):
        """The egg in this place of the inventory, once the list of eggs is open."""
        self.send(struct.pack("<HH", 0x1a7, egg + 2))

    def take(self, item):
        self.send(struct.pack("<HI", 0x362, item))

    def store(self, place, amount):
        """From this place of the inventory into the open storage."""
        self.send(struct.pack("<HHI", 0x364, place + 2, amount))

    def take_back(self, place, amount):
        """From this place of the open storage."""
        self.send(struct.pack("<HHI", 0x365, place + 1, amount))

    def close_storage(self):
        """It is saved then, with the character."""
        self.send(struct.pack("<H", 0x193))

    def click(self, npc):
        self.send(struct.pack("<HIB", 0x90, npc, 1))

    def next(self, npc):
        self.send(struct.pack("<HI", 0xb9, npc))

    def choose(self, npc, choice):
        self.send(struct.pack("<HIB", 0xb8, npc, choice))

    def end_dialog(self, npc):
        self.send(struct.pack("<HI", 0x146, npc))

    def talk(self, npc, *choices, patience=2):
        """A whole dialog: Next where there is one, these choices in its menus (and then out of them), and its end."""
        choices = list(choices)
        at = self.got
        self.click(npc)
        # Next, Close, a menu, a number and a line to fill in: what the server sends for each, the NPC's id in it
        asks = re.compile(rb"(\xb5\0|\xb6\0|\xb7\0..|\x42\x01|\xd4\x01)" + re.escape(struct.pack("<I", npc)), re.S)
        while asked := self._next_ask(asks, at, patience):
            kind, at = asked
            if kind == 0xb5:
                self.next(npc)
            elif kind == 0xb6:
                break
            elif kind == 0xb7:
                self.choose(npc, choices.pop(0) if choices else 255)  # 255: Cancel
            elif kind == 0x142:
                self.send(struct.pack("<HIi", 0x143, npc, 0))
            else:
                self.send(struct.pack("<HHIB", 0x1d5, 9, npc, 0))
        self.end_dialog(npc)
        time.sleep(0.3)

    def _next_ask(self, asks, at, patience):
        deadline = time.monotonic() + patience
        while time.monotonic() < deadline:
            with self.reading:
                seen, got = self.seen, self.got
            if found := asks.search(seen, max(0, len(seen) - (got - at))):
                return struct.unpack("<H", found[1][:2])[0], got - len(seen) + found.end()
            time.sleep(0.05)

    def organize(self, name):
        self.send(struct.pack("<H24sBB", 0x1e8, text(name, 24), 0, 0))

    def invite(self, name):
        self.send(struct.pack("<H24s", 0x2c4, text(name, 24)))

    def leave_party(self):
        self.send(struct.pack("<H", 0x100))

    def expel(self, account, name):
        self.send(struct.pack("<HI24s", 0x103, account, text(name, 24)))

    def shop(self, vendor, patience=5):
        """What a player's shop has: (item, amount, price) of each thing. Nothing when it closed meanwhile."""
        at = self.got
        self.send(struct.pack("<HI", 0x130, vendor))
        deadline = time.monotonic() + patience
        while time.monotonic() < deadline:
            with self.reading:
                seen, got = self.seen, self.got
            head = re.search(rb"\x3d\x0b(..)" + re.escape(struct.pack("<I", vendor)), seen[max(0, len(seen) - (got - at)):], re.S)
            if head:
                size = struct.unpack("<H", head[1])[0]
                rows = head.string[head.start() + 12:head.start() + size]
                if len(rows) == size - 12:
                    return [(item, amount, price) for price, amount, _, _, item in
                            (struct.unpack_from("<IHhBI", rows, i) for i in range(0, len(rows), 64))]
            time.sleep(0.05)
        return []

    def respawn(self):
        self.send(struct.pack("<HB", 0xb2, 0))

    def logout(self):
        self.open = False
        try:
            self.sock.shutdown(socket.SHUT_RDWR)  # the reading thread holds the socket open otherwise
        except OSError:
            pass  # closed already
        self.sock.close()

    def quit(self):
        """Logs out and waits until the servers know: the account can come back."""
        self.logout()
        deadline = time.monotonic() + 20
        while self.servers.sql("SELECT online FROM char WHERE char_id = ? AND online <> 0", self.char):
            if time.monotonic() > deadline:
                raise AssertionError(f"{self.name} is still online")
            time.sleep(0.2)
        time.sleep(1)  # the login server's turn

    # and what came of it
    def ask(self, command, *args, timeout=20):
        """The helper NPC's answer: its words as a list, numbers as numbers."""
        Client.asked += 1
        mark = f"LIVE {Client.asked} "
        deadline = time.monotonic() + timeout
        again = 0
        while mark not in (log := self.servers.log()):
            now = time.monotonic()
            if now > deadline:
                raise AssertionError(f"no answer to {command} {args}:\n{log[-2000:]}")
            if now > again:  # lost while a map loads: the server takes nothing from a client that is on none
                self.whisper("npc:live", "#".join([command, str(Client.asked), *map(str, args)]))
                again = now + 3
            time.sleep(0.05)
        while "\n" not in (line := log.split(mark, 1)[1]):
            log = self.servers.log()
        return [int(w) if re.fullmatch(r"-?\d+", w) else w
                for w in re.sub(r"\x1b\[[0-9;]*m", "", line.split("\n", 1)[0]).strip().split("|")]

    def until(self, wanted, command, *args, timeout=20):
        """Asks until `wanted` holds of the answer, and gives that answer."""
        deadline = time.monotonic() + timeout
        while not wanted(answer := self.ask(command, *args)):
            if time.monotonic() > deadline:
                raise AssertionError(f"{command} {args} still answers {answer} after {timeout} s")
            time.sleep(0.2)
        return answer

    def warp(self, map_, x, y):
        self.ask("warp", map_, x, y)
        return self.until(lambda a: a[0] == map_, "where")

    def wait_seen(self, words, timeout=10):
        deadline = time.monotonic() + timeout
        while words.encode() not in self.seen:
            if time.monotonic() > deadline:
                raise AssertionError(f"the client was never sent {words!r}")
            time.sleep(0.1)
