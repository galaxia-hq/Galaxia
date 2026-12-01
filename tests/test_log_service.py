"""The log service's writers (DESIGN.md, "Steps 16-21", 3.2; step 19): ag's store and manager where GALAXIA_LOG_SOCKET
names it (the context server's workers, the agent service), the agent layer's writer, the platform's (apps' events);
what a call does while it is down. The service itself: test_log_core.py."""

import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from galaxia.core import home as homes  # noqa: E402
from galaxia.core.clients import log as log_client  # noqa: E402
from galaxia.core.log import query  # noqa: E402
from test_log_core import ServiceBase  # noqa: E402


def start_service(home: str) -> subprocess.Popen:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", log_client.ENV)}
    env["PYTHONPATH"] = ROOT
    p = subprocess.Popen([sys.executable, "-P", "-m", "galaxia.core.log.service", "--home", home], cwd=ROOT, env=env,
                         stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if not log_client.wait_for(homes.log_socket(home), 10):
        p.kill()
        raise RuntimeError(f"no log service: {p.stdout.read().decode(errors='replace')}")
    return p


class AgThroughTheServiceTest(ServiceBase):
    """ag's store and manager, where the environment names the home's log service: every event write there."""

    def setUp(self):
        super().setUp()
        from galaxia.agents.context.store import paths
        ag = os.path.join(self.home, "ag")
        patches = [mock.patch.dict(os.environ, {log_client.ENV: self.path}),
                   mock.patch.object(paths, "AG_HOME", ag), mock.patch.object(paths, "TRACE_DIR",
                                                                              os.path.join(ag, "gatherers"))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        from galaxia.agents.context.store import schema
        self.addCleanup(schema.release)

    def manager(self):
        from galaxia.agents.context.home import home as ag_home
        m = ag_home(os.path.join(self.home, "ag")).manager("g")
        m.init("g")
        return m

    def test_a_request_s_events_in_one_request_and_no_doorbell_for_them(self):
        from galaxia.agents.context import manager as ag_manager
        from galaxia.agents.context.worker import Server
        m = self.manager()
        rung, asked = [], []
        real = log_client.Client.call

        def counted(client, op, *a, **k):
            asked.append(op)
            return real(client, op, *a, **k)
        events = Server.events_of(m, "g", [{"type": "user_message", "id": f"u{i}", "payload": {"i": i},
                                            "text": f"m {i}"} for i in range(5)], {"channel": "c1"})
        with mock.patch.object(ag_manager, "notify", lambda *a, **k: rung.append(a)), \
                mock.patch.object(log_client.Client, "call", counted):
            rows, kept = m.insert_events("g", events)
        self.assertEqual((len([r for r in rows if r]), kept), (5, []))
        self.assertEqual(asked, ["insert"])
        self.assertEqual([a for a in rung if a[1] == "events"], [])                  # its `follow` tells of them
        rows, _ = m.insert_events("g", events[:2])
        self.assertEqual(rows, [None, None])
        self.assertEqual(m.withdraw("g", {"channel": "c1"}, [1]), 1)
        self.assertEqual(m.insert_events("g", events[:1]), ([None], [1]))           # sent again: in reads again
        counted_ = m.record_counts("g", {"channel": "c1"}, {"u2": 42}, {}, [])
        self.assertEqual(counted_["events"], 1)
        with query.reading(self.db) as conn:
            self.assertEqual(query.row(conn, 3, ("tokens", "counted")), {"tokens": 42, "counted": 1})
            self.assertIn("p_channel", query.columns(conn, "_reads"))               # declared on each table

    def test_its_rewrite_while_the_service_is_down_is_an_error_built_from_nothing(self):
        from galaxia.agents.context.worker import Server
        m = self.manager()
        server = Server(lambda g: m)
        self._stop()
        began = time.monotonic()
        got = server.handle({"op": "rewrite", "gatherer": "g", "properties": {"channel": "c1"},
                             "events": [{"type": "user_message", "id": "x", "payload": {}}]})
        self.assertLess(time.monotonic() - began, 2.0)
        self.assertIsNone(got["context"])
        self.assertIn("log service is down", got["error"])

    def test_the_agent_layer_s_writer_tries_again_while_the_service_restarts(self):
        from galaxia.core.log import writer
        from galaxia.core import home as hk
        with mock.patch.object(hk, "HOME", os.path.join(self.home, "ag")):
            self.manager()
            self._stop()
            later = threading.Timer(0.6, lambda: setattr(self, "proc", start_service(self.home)))
            later.start()
            began = time.monotonic()
            rows = writer.insert(self.home, "g", [{"type": "x.y", "payload": {"n": 1}}], {"channel": "c1"})
            later.join()
        self.assertGreater(time.monotonic() - began, 0.5)
        self.assertEqual(len(rows), 1)
        with query.reading(self.db) as conn:
            self.assertEqual(len(query.rows(conn, types=["x.y"])), 1)


class PlatformWritesTest(ServiceBase):
    """The platform's writes of apps' events (application_layer/server/events_log.py): to the log service."""

    def test_its_types_declared_once_its_events_typed_and_tagged(self):
        from application_layer.server.app_events import EventTypeSpec, PropertySpec
        from application_layer.server.events_log import EventsLog, NoLog
        log = EventsLog(self.home)
        with self.assertRaisesRegex(NoLog, "no database for gatherer g"):
            log.insert("g", [{"type": "app_opened", "payload": {}}])
        self.call("open", db=self.db, create=True)
        t = EventTypeSpec("app_opened", [PropertySpec("app", required=True), PropertySpec("instance"),
                                         PropertySpec("channel", identifies=True)])
        seen = []
        feed = log_client.follow(self.path, seen.append)
        self.addCleanup(feed.close)
        self.assertTrue(feed.following.wait(5))
        asked = []
        real = log_client.Client.call
        with mock.patch.object(log_client.Client, "call", lambda c, op, *a, **k: asked.append(op) or real(c, op, *a, **k)):
            log.insert("g", [{"type": "app_opened", "payload": {"n": 1}}], {"app": "notes", "instance": "i1"}, [t])
            log.insert("g", [{"type": "app_opened", "payload": {"n": 2}, "properties": {"by": "x"}}],
                       {"app": "notes", "channel": "c1"}, [t])
        self.assertEqual(asked, ["declare", "insert", "insert"])
        with query.reading(self.db) as conn:
            got = query.rows(conn, types=["app_opened"])
        self.assertEqual([r["properties"] for r in got], [{"app": "notes", "instance": "i1"},
                                                          {"app": "notes", "channel": "c1", "by": "x"}])
        end = time.time() + 5
        while len([c for c in seen if c["kind"] == "rows"]) < 2 and time.time() < end:
            time.sleep(0.02)
        self.assertEqual([c["tag"] for c in seen if c["kind"] == "rows"], [{"gatherer": "g"}] * 2)

    def test_with_no_service_written_here_and_the_doorbell_rung(self):
        from application_layer.server.events_log import EventsLog
        self.call("open", db=self.db, create=True)
        self._stop()
        listeners = os.path.join(self.home, "ag", "listeners")
        os.makedirs(listeners, exist_ok=True)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        sock.bind(os.path.join(listeners, "t.sock"))
        sock.settimeout(5)
        self.addCleanup(sock.close)
        rows = EventsLog(self.home).insert("g", [{"type": "x.y", "payload": {}}], {"channel": "c1"})
        self.assertEqual(rows, [1])
        msg = json.loads(sock.recv(65536))
        self.assertEqual((msg["gatherer"], msg["what"], msg["row"], msg["properties"]), ("g", "events", 1,
                                                                                       {"channel": "c1"}))


if __name__ == "__main__":
    unittest.main()
