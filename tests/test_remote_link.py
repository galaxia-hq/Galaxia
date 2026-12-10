"""(DESIGN.md, step 45, R1) A server's sockets reached from a Galaxia instance of it on another machine, over the link
the server holds -- the machine a local stand-in (its reach this Python, as tests/test_machines.py's), the instance's
home a folder of the test's own whose data.json names its data folder, relative to it. A scratch server's folder runs
its log service (the database service in its process), db-watch and router; its machines service lists the machine as
an instance. Then, through the far end's sockets in the instance's data folder (core/home.py's upstream_db_socket,
upstream_log_socket, router_socket): the database service reads and writes galaxia.db, the write seen in the server's
file; the log service stores an event; the router joined as an instance would join it, calls passed both ways. A channel
to the server from a machine not listed as an instance is refused, and to anything but those three; with the link
killed, clients are told plainly at once (DbDown, LogDown, the router's link down), never left waiting, and the sockets
work again once the link is back. The server's supervisor runs its machines service (`server-machines`) only while an
instance is listed, `galaxia restart --server-machines` restarts it there, and the far end's socket paths follow
core/home.py's rule, short and long. Each test's supervisors and the machine's far end end with it."""

import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import _suite_home  # noqa: E402,F401 - the suite's home, never the user's, before anything reads one
from galaxia.cli import server, supervised  # noqa: E402
from galaxia.core import home as homes  # noqa: E402
from galaxia.core.clients import log as log_client  # noqa: E402
from galaxia.core.clients import supervisor as sv  # noqa: E402
from galaxia.core.db import client as db_client  # noqa: E402
from galaxia.core.link import attach  # noqa: E402
from galaxia.core.machines import machines_client, service, store  # noqa: E402
from galaxia.core.router.link import RouterLink  # noqa: E402
from galaxia.utils import rpc  # noqa: E402

PY = sys.executable
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("GALAXIA_", "AG_")) and k != "PYTHONPATH"}


def until(test, wait=30.0):
    end = time.time() + wait
    while time.time() < end:
        got = test()
        if got:
            return got
        time.sleep(0.05)
    return test()


def instance_home(root, name="i", data="d"):
    """A Galaxia instance's home on "the machine": its data.json naming `data`, relative to it."""
    home = os.path.join(root, name)
    os.makedirs(home)
    with open(os.path.join(home, homes.DATA_FILE), "w", encoding="utf-8") as fh:
        json.dump({"folder": data}, fh)
    return home


def stop_supervisor(folder):
    pid = sv.running(folder)
    if pid is None:
        return
    try:
        server.stop(folder, wait=20) if homes.is_server(folder) else sv.connect(folder).shutdown()
    except Exception:  # noqa: BLE001
        pass
    if sv.running(folder) is not None and pid > 0:
        try:
            os.killpg(pid, signal.SIGKILL)                          # (each supervisor a session, a group, of its own)
        except OSError:
            pass


class SocketRuleTest(unittest.TestCase):
    """attach.py's copy of core/home.py's socket rule and data rule (it can't import them: it runs where Galaxia is
    not installed): the same paths, a short folder's and one too long for a socket's."""

    def test_the_far_ends_sockets_are_where_core_home_says(self):
        tmp = os.path.realpath(tempfile.mkdtemp(prefix="gx-rs-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        short = instance_home(tmp, "i")
        long_ = instance_home(tmp, "i" * 60, data="d" * 30)
        for home in (short, long_):
            data = attach.data_folder(home)
            self.assertEqual(data, homes.data(home))
            got = dict((name, attach.socket_path(data, file)) for name, file in attach.SERVER_SOCKETS)
            self.assertEqual(got, {"db": homes.upstream_db_socket(home), "log": homes.upstream_log_socket(home),
                                   "router": homes.router_socket(home)})
            self.assertEqual([file for _, file in attach.SERVER_SOCKETS],
                             [homes.UPSTREAM_DB_SOCKET, homes.UPSTREAM_LOG_SOCKET, homes.ROUTER_SOCKET])
            for path in got.values():
                self.assertLess(len(os.fsencode(path)), homes.SOCKET_MAX)
        self.assertEqual(homes.upstream_db_socket(short), os.path.join(short, "d", "run", "upstream", "db.sock"))
        far = homes.upstream_db_socket(long_)                       # (too long: one file in the temporary folder)
        self.assertEqual(os.path.dirname(far), tempfile.gettempdir())
        self.assertRegex(os.path.basename(far), r"^galaxia-[0-9a-f]{16}-upstream-db\.sock$")
        self.assertRegex(os.path.basename(homes.router_socket(long_)), r"^galaxia-[0-9a-f]{16}-router\.sock$")

    def test_the_data_folder_as_core_home_reads_it(self):
        tmp = os.path.realpath(tempfile.mkdtemp(prefix="gx-rs-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        home = os.path.join(tmp, "h")
        os.makedirs(home)
        for said in (os.path.join(tmp, "abs"), "rel", "../up", "~/gx-r1-not-made"):
            with open(os.path.join(home, homes.DATA_FILE), "w", encoding="utf-8") as fh:
                json.dump({"folder": said}, fh)
            homes._data_seen.pop(home, None)
            self.assertEqual(attach.data_folder(home), homes.data(home), said)
        with open(os.path.join(home, homes.DATA_FILE), "w", encoding="utf-8") as fh:
            json.dump({"folder": " "}, fh)
        with self.assertRaisesRegex(ValueError, "names no folder"):
            attach.data_folder(home)
        os.unlink(os.path.join(home, homes.DATA_FILE))
        with self.assertRaisesRegex(ValueError, "is not there"):
            attach.data_folder(home)


class StoreTest(unittest.TestCase):
    """(machines 1.9) An instance listed: only its name, reach and home, and `instance`; never a client."""

    def test_an_instance_is_listed_as_one_and_is_never_a_client(self):
        home = tempfile.mkdtemp(prefix="gx-rst-")
        self.addCleanup(shutil.rmtree, home, True)
        self.assertEqual(store.instances(home), [])
        self.assertFalse(os.path.exists(homes.machines_file(home) + ".lock"), "nothing made by a look")
        entry = store.add(home, "vm", ["ssh", "vm", "python3"], "~/.galaxia-vm", instance=True, used=True)
        self.assertEqual(entry, {"name": "vm", "reach": ["ssh", "vm", "python3"], "home": "~/.galaxia-vm",
                                 "instance": True})
        store.add(home, "box", ["ssh", "box", "python3"])
        self.assertEqual([e["name"] for e in store.instances(home)], ["vm"])
        listed = {e["name"]: e for e in store.load(home)}
        self.assertEqual((store.instance(listed["vm"]), store.used(listed["vm"]), store.client(listed["vm"])),
                         (True, False, False))
        self.assertEqual((store.instance(listed["box"]), store.used(listed["box"])), (False, True))
        self.assertTrue(store.set_folders(home, "vm", ["~/x"]))
        self.assertTrue(store.instance({e["name"]: e for e in store.load(home)}["vm"]), "kept through a change")
        with self.assertRaisesRegex(ValueError, "no client"):
            store.check("vm2", ["ssh", "vm2", "python3"], "~/.g", client=True, instance=True)

    def test_only_a_servers_folder_lists_one(self):
        home = os.path.realpath(tempfile.mkdtemp(prefix="gx-rst-"))
        self.addCleanup(shutil.rmtree, home, True)
        machines = service.Machines(home)
        self.addCleanup(machines.close)
        with self.assertRaisesRegex(rpc.Refused, "only a server's folder lists its Galaxia instances"):
            machines.add("vm", [PY, "-"], os.path.join(home, "i"), instance=True)
        self.assertEqual(store.load(home), [])


class Remote(unittest.TestCase):
    """A scratch server's folder `srv` running its log service, db-watch and router; a Galaxia instance's home `inst`
    on "the machine", its data in `inst`/d."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="gx-rl-"))     # (short: its sockets are in its folders)
        self.srv = os.path.join(self.tmp, "s")
        homes.mark_server(self.srv)
        self.inst = instance_home(self.tmp)
        self.data = os.path.join(self.inst, "d")
        self.closing = []
        self.addCleanup(self._end)
        got = server.start(self.srv)
        self.assertEqual([(e.service, e.answers) for e in got], [("log", True), ("db-watch", True), ("router", True)])

    def _end(self):
        for close in reversed(self.closing):
            try:
                close()
            except Exception:  # noqa: BLE001
                pass
        for folder in (self.srv, self.inst):
            stop_supervisor(folder)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def sockets(self):
        return {"db": homes.upstream_db_socket(self.inst), "log": homes.upstream_log_socket(self.inst),
                "router": homes.router_socket(self.inst)}

    def router_link(self, socket, instance, served):
        def serve(frm, op, args):
            served.append((frm, op, args))
            return {"by": instance, "op": op, "args": args}
        link = RouterLink(socket, instance, instance, self.tmp, serve, said=lambda text: None).start()
        self.closing.append(link.close)
        self.assertTrue(until(lambda: link.connected, 20), f"{instance} did not join the router at {socket}")
        return link


class LinkTest(Remote):
    """The machines service's handlers in the test's own process (its reach's process at hand)."""

    def setUp(self):
        super().setUp()
        self.machines = service.Machines(self.srv)
        self.closing.append(self.machines.close)
        self.machines.add("vm", [PY, "-"], self.inst, instance=True)
        self.assertTrue(until(lambda: self.state()["state"] == "reachable", 60), self.state())
        self.vm = self.machines.machines["vm"]

    def state(self):
        return self.machines.state("vm")[0]

    def test_the_far_end_listens_on_the_servers_three_sockets_in_the_data_folder(self):
        state = self.state()
        self.assertEqual((state["started"], state["pid"], state["there"]), (False, None, self.inst))
        self.assertIsNone(sv.running(self.inst), "no supervisor started in the instance's home")
        self.assertEqual(self.vm.token, None)
        for name, path in self.sockets().items():
            self.assertTrue(until(lambda: os.path.exists(path), 10), name)
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600, name)
        self.assertEqual(os.stat(os.path.join(self.data, "run", "upstream")).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(os.path.join(self.data, "run")).st_mode & 0o777, 0o700)
        self.assertFalse(os.path.exists(os.path.join(self.inst, "run", attach.BACK)), "no way back")
        self.assertFalse(os.path.exists(homes.machine_socket(self.srv, "vm")), "no supervisor of it reached here")
        listed = self.machines.list()
        self.assertEqual([(e["name"], e["instance"], e["used"]) for e in listed], [("vm", True, False)])

    def test_the_database_service_through_the_link(self):
        db = os.path.join(self.srv, "galaxia.db")
        conn = db_client.connect(db, socket=self.sockets()["db"], name="r1-test")
        self.closing.append(conn.close)
        conn.execute("CREATE TABLE IF NOT EXISTS r1_probe (k TEXT PRIMARY KEY, v TEXT)")
        with conn:
            conn.execute("INSERT INTO r1_probe VALUES (?, ?)", ("from-the-instance", "written over the link"))
        got = conn.execute("SELECT v FROM r1_probe WHERE k = ?", ("from-the-instance",)).fetchone()
        self.assertEqual(got[0], "written over the link")
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as direct:         # (the server's own file)
            self.assertEqual(direct.execute("SELECT v FROM r1_probe").fetchall(), [("written over the link",)])

    def test_the_log_service_through_the_link(self):
        db = os.path.join(self.srv, "log.db")
        client = log_client.Client(self.sockets()["log"])
        self.closing.append(client.close)
        client.call("open", db=db, create=True)
        eid = uuid.uuid4().hex
        rows = client.call("insert", db=db, add_types=True,
                           events=[{"type": "r1.probe", "id": eid, "payload": {"from": "the instance"}}])["rows"]
        self.assertEqual(len(rows), 1)
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as direct:
            self.assertEqual(direct.execute("SELECT event_id, payload_json FROM events WHERE row_id = ?",
                                            (rows[0],)).fetchone(), (eid, json.dumps({"from": "the instance"})))

    def test_the_router_through_the_link_calls_both_ways(self):
        here, there = [], []
        local = self.router_link(homes.router_socket(self.srv), "on-the-mac", here)
        remote = self.router_link(self.sockets()["router"], "on-the-vm", there)
        self.assertEqual(local.call("on-the-vm", "ping", {"n": 1}),
                         {"by": "on-the-vm", "op": "ping", "args": {"n": 1}})
        self.assertEqual(remote.call("on-the-mac", "ping", {"n": 2}),
                         {"by": "on-the-mac", "op": "ping", "args": {"n": 2}})
        self.assertEqual((here, there), ([("on-the-vm", "ping", {"n": 2})], [("on-the-mac", "ping", {"n": 1})]))
        self.assertEqual(local.up(), {"on-the-mac": True, "on-the-vm": True})

    def test_a_channel_to_the_server_only_from_an_instance_and_only_to_its_three(self):
        for to in ({"server": "anything-else"}, {"server": None}, {"server": "supervisor"}):
            with self.assertRaises(OSError) as caught:
                self.vm.back(to)
            self.assertIn("an instance reaches the server's database, log and router", caught.exception.strerror)
        with self.assertRaisesRegex(OSError, "not lent"):
            self.vm.back("back")                                        # (the way back unchanged: never lent)
        sock, _connecting = self.vm.back({"server": "db"})
        sock.close()
        other = types.SimpleNamespace(instance=False, name="box", stopped=threading.Event(), owner=self.machines)
        other.to_server = lambda name: service.Machine.to_server(other, name)
        with self.assertRaises(OSError) as caught:
            service.Machine.back(other, {"server": "db"})
        self.assertIn("box is not listed as a Galaxia instance of this server", caught.exception.strerror)
        for refused in ("supervisor", "use", "lend", "serve"):
            with self.assertRaisesRegex(rpc.Refused, "is a Galaxia instance of this server"):
                {"supervisor": lambda: self.machines.starting("server", "vm"),
                 "use": lambda: self.machines.use("vm"),
                 "lend": lambda: self.machines.lend("vm"),
                 "serve": lambda: self.machines.serve("vm")}[refused]()
        # (its server's socket not answering: refused in plain words)
        with server.connected(self.srv) as (client, _env):
            from galaxia.core.router import server as router
            from galaxia.core import services
            services.stop(router.declared(), client)
        with self.assertRaises(OSError) as caught:
            self.vm.back({"server": "router"})
        self.assertIn("the server's router does not answer at", caught.exception.strerror)

    def test_the_link_killed_clients_told_at_once_then_it_works_again(self):
        db = os.path.join(self.srv, "galaxia.db")
        socks = self.sockets()
        conn = db_client.connect(db, socket=socks["db"], name="r1-test")
        self.closing.append(conn.close)
        conn.execute("CREATE TABLE IF NOT EXISTS r1_probe (k TEXT PRIMARY KEY, v TEXT)")
        conn.commit()
        remote = self.router_link(socks["router"], "on-the-vm", [])
        log = log_client.Client(socks["log"])
        self.closing.append(log.close)
        log.call("stats")
        conn.execute("BEGIN")
        conn.execute("INSERT INTO r1_probe VALUES ('mid', 'never committed')")

        said = []
        self.addCleanup(setattr, service, "say", service.say)
        service.say = said.append                                       # (what machines.log would say)
        self.vm.entry["reach"] = [os.path.join(self.tmp, "no-such-python")]    # (its next tries fail: kept down)
        os.killpg(self.vm.proc.pid, signal.SIGKILL)
        self.assertTrue(until(lambda: self.state()["state"] == "unreachable", 20), self.state())

        began = time.monotonic()
        with self.assertRaises(sqlite3.OperationalError) as caught:        # (TransactionLost: its session gone)
            conn.execute("INSERT INTO r1_probe VALUES ('mid2', 'never')")
        self.assertIsInstance(caught.exception, (db_client.TransactionLost, db_client.DbDown))
        try:
            conn.rollback()
        except sqlite3.Error:
            pass
        with self.assertRaises(db_client.DbDown):
            fresh = db_client.connect(db, socket=socks["db"], name="r1-test")
            self.closing.append(fresh.close)
            fresh.execute("SELECT 1").fetchone()
        with self.assertRaises(log_client.LogDown):
            log.call("stats")
        self.assertTrue(until(lambda: not remote.connected, 10), "the router's link saw it go")
        self.assertLess(time.monotonic() - began, 20.0, "told, not left waiting")
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as direct:
            self.assertEqual(direct.execute("SELECT count(*) FROM r1_probe").fetchone()[0], 0)
        self.assertTrue(until(lambda: "its reach did not start" in (self.state()["why"] or ""), 20), self.state())
        self.assertTrue(any(s.startswith("vm: the link to the Galaxia instance there is down (the pipe closed")
                            for s in said), said)

        self.vm.entry["reach"] = [PY, "-"]                                     # (back: tried at once)
        self.machines.retry("vm")
        self.assertTrue(until(lambda: self.state()["state"] == "reachable", 60), self.state())
        self.assertTrue(any(s.startswith("vm: the link to the Galaxia instance there is up") for s in said), said)
        try:                                        # (told DbDown while down: its transaction said lost once, now)
            conn.execute("SELECT 1")
        except db_client.TransactionLost:
            pass
        self.assertEqual(conn.execute("SELECT count(*) FROM r1_probe").fetchone()[0], 0)
        self.assertTrue(log.call("stats") is not None)
        self.assertTrue(until(lambda: remote.connected, 20), "joined the router again by itself")
        here = self.router_link(homes.router_socket(self.srv), "on-the-mac", [])
        self.assertEqual(here.call("on-the-vm", "ping", {})["by"], "on-the-vm")

    def test_the_sockets_go_with_the_link(self):
        socks = self.sockets()
        self.assertTrue(all(until(lambda p=p: os.path.exists(p), 10) for p in socks.values()))
        self.assertTrue(self.machines.remove("vm"))
        self.assertTrue(until(lambda: not any(os.path.exists(p) for p in socks.values()), 20),
                        [p for p in socks.values() if os.path.exists(p)])
        self.assertFalse(db_client.ping(socks["db"]))


class FarEndRefusesTest(Remote):
    """A far end that can't serve an instance says why, and the link is kept trying."""

    def test_a_home_with_no_data_json_or_whose_data_is_a_servers_folder(self):
        machines = service.Machines(self.srv)
        self.closing.append(machines.close)
        os.unlink(os.path.join(self.inst, homes.DATA_FILE))
        machines.add("vm", [PY, "-"], self.inst, instance=True)
        self.assertTrue(until(lambda: machines.state("vm")[0]["why"], 60))
        self.assertIn("data.json is not there", machines.state("vm")[0]["why"])
        with open(os.path.join(self.inst, homes.DATA_FILE), "w", encoding="utf-8") as fh:
            json.dump({"folder": self.srv}, fh)
        machines.retry("vm")
        self.assertTrue(until(lambda: "a server's own folder" in (machines.state("vm")[0]["why"] or ""), 60),
                        machines.state("vm")[0])
        self.assertTrue(os.path.exists(homes.router_socket(self.srv)), "the server's own router untouched")
        self.assertIsNone(sv.running(self.inst))


class ServerMachinesTest(Remote):
    """The server's supervisor runs its machines service, `server-machines`, only while it lists an instance."""

    def held(self, folder):
        client = sv.connect(folder)
        try:
            return {p["name"]: p for p in client.list() if p["state"] != "exited"}
        finally:
            client.close()

    def galaxia(self, home, *args):
        return subprocess.run([PY, "-P", "-m", "galaxia.cli", "--home", home, *args], cwd=self.tmp,
                              capture_output=True, text=True, timeout=180, env=dict(ENV, PYTHONPATH=ROOT))

    def machines(self):
        client = machines_client.connect(homes.machines_socket(self.srv), name="r1-test")
        self.closing.append(client.rpc.close)
        return client

    def test_run_restarted_and_stopped_by_the_servers_supervisor(self):
        self.assertEqual(set(self.held(self.srv)), {"log", "db-watch", "router"})
        self.assertNotIn(service.SERVER_NAME, [s.name for s in supervised.declared(self.srv)])
        store.add(self.srv, "vm", [PY, "-"], self.inst, instance=True)
        self.assertEqual([s.name for s in supervised.declared(self.srv)],
                         ["log", "db-watch", "router", service.SERVER_NAME])
        got = server.start(self.srv)
        self.assertEqual([(e.service, e.started, e.answers) for e in got][-1], (service.SERVER_NAME, True, True))
        held = self.held(self.srv)
        argv = subprocess.run(["ps", "-o", "command=", "-p", str(held[service.SERVER_NAME]["pid"])],
                              capture_output=True, text=True).stdout.split()
        self.assertEqual(argv[argv.index("-m") + 1], "galaxia.core.machines.service")
        self.assertEqual(argv[argv.index("--home") + 1], self.srv)
        client = self.machines()
        self.assertTrue(until(lambda: client.state("vm")[0]["state"] == "reachable", 60), client.state("vm"))
        self.assertTrue(until(lambda: db_client.ping(homes.upstream_db_socket(self.inst)), 10))
        with open(os.path.join(self.srv, "logs", "machines.log"), encoding="utf-8") as fh:
            self.assertIn("vm: the link to the Galaxia instance there is up", fh.read())

        home = os.path.join(self.tmp, "h")                              # (an instance on this machine: its server's)
        os.makedirs(home)
        homes.point_data(home, self.srv)
        got = self.galaxia(home, "server", "status")
        self.assertRegex(got.stdout, r"machines:\s+server-machines  pid \d+  running")
        before = held[service.SERVER_NAME]["pid"]
        got = self.galaxia(home, "restart", "--server-machines")
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("the server's machines service runs again", got.stderr)
        self.assertNotEqual(self.held(self.srv)[service.SERVER_NAME]["pid"], before)
        self.assertIsNone(sv.running(home), "the instance's supervisor not asked")
        client = self.machines()
        self.assertTrue(until(lambda: client.state("vm")[0]["state"] == "reachable", 60), client.state("vm"))
        with open(os.path.join(self.srv, "logs", "machines.log"), encoding="utf-8") as fh:
            said = fh.read()
        self.assertEqual(said.count("vm: the link to the Galaxia instance there is up"), 2, said[-3000:])
        before = {n: p["pid"] for n, p in self.held(self.srv).items()}   # (named on the server's folder: its own)
        got = self.galaxia(self.srv, "restart", "--server-machines", "--router")
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("the server's router runs again", got.stderr)
        self.assertIn("the server's machines service runs again", got.stderr)
        now = {n: p["pid"] for n, p in self.held(self.srv).items()}
        self.assertEqual({n for n in now if now[n] != before.get(n)}, {"router", service.SERVER_NAME})
        client = self.machines()
        self.assertTrue(until(lambda: client.state("vm")[0]["state"] == "reachable", 60), client.state("vm"))

        self.assertTrue(client.remove("vm"))
        got = server.start(self.srv)
        self.assertEqual([e.service for e in got], ["log", "db-watch", "router"])
        self.assertEqual(set(self.held(self.srv)), {"log", "db-watch", "router"})
        self.assertTrue(until(lambda: not os.path.exists(homes.upstream_db_socket(self.inst)), 20))
        got = self.galaxia(home, "restart", "--server-machines")
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("lists no Galaxia instance on another machine", got.stderr)


if __name__ == "__main__":
    unittest.main()
