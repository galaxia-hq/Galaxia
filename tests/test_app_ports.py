"""Each app's panel on a port of its own (application_layer/dashboard/app_ports.py): a port chosen once per home and kept,
so a panel's origin -- and the storage the browser keeps for it -- is the same after a restart; another chosen (and
kept) when the one kept is taken; the dashboard listening on each, an app found after it started too, and each port
answering for its own app alone, with the checks an app's origin gets (api/apps.py's `Origins`)."""
import http.client
import json
import os
import socket
import sys
import threading
import time
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from application_layer.dashboard import app_ports, server  # noqa: E402
from test_dashboard_app_host import NOTES, HostBase, insert_here, write_app  # noqa: E402


def ask(port, path, method="GET", host=None, origin=None, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    headers = {"Host": host or f"127.0.0.1:{port}"}
    if origin:
        headers["Origin"] = origin
    if body is not None:
        headers["Content-Type"] = "application/json"
    conn.request(method, path, json.dumps(body) if body is not None else None, headers)
    r = conn.getresponse()
    raw = r.read()
    conn.close()
    return r.status, raw


def named(name: str) -> str:
    """The test's Notes app, named `name`: its manifest."""
    return NOTES.replace('name = "notes"', f'name = "{name}"').replace('name = "notes.added"', f'name = "{name}.added"')


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class PortsTest(HostBase):
    def test_a_port_is_chosen_once_and_kept_in_the_home(self):
        one = app_ports.Ports()
        port = one.port("notes")
        self.assertEqual(one.origin("notes"), f"http://127.0.0.1:{port}")
        self.assertEqual(app_ports.Ports().port("notes"), port)                # another dashboard of the home: the same
        self.assertEqual(app_ports.kept(), {"notes": port})
        self.assertNotEqual(app_ports.Ports().port("slack"), port)             # another app: another port
        self.assertEqual(set(app_ports.kept()), {"notes", "slack"})

    def test_listening_takes_the_port_kept_and_another_once_it_is_taken(self):
        kept = free_port()
        app_ports.keep("notes", kept)
        ports = app_ports.Ports(listening=True)
        self.addCleanup(ports.close)
        [sock] = ports.listen(["notes"])
        self.assertEqual(sock.getsockname()[1], kept)
        self.assertEqual(ports.name_at(kept), "notes")
        self.assertEqual(ports.listen(["notes"]), [])                          # listened on once
        again = app_ports.Ports(listening=True)                                # its port taken now (by the first)
        self.addCleanup(again.close)
        [other] = again.listen(["notes"])
        self.assertNotEqual(other.getsockname()[1], kept)
        self.assertEqual(app_ports.kept()["notes"], other.getsockname()[1])   # the new one kept from now on
        self.assertEqual(again.origin("notes"), f"http://127.0.0.1:{other.getsockname()[1]}")
        self.assertIsNone(again.name_at(kept))

    def test_the_server_hands_on_a_socket_listened_on_after_it_started(self):
        ports = app_ports.Ports(listening=True)
        self.addCleanup(ports.close)
        ports.listen(["a"])
        given = []
        self.assertEqual(len(ports.serve(given.append)), 1)                   # those so far: served as it starts
        ports.listen(["a", "b"])
        self.assertEqual([s.getsockname()[1] for s in given], [ports.port("b")])
        self.assertEqual(app_ports.Ports().port("a"), ports.port("a"))


class ServedPortsTest(HostBase):
    def serve(self):
        httpd = server.serve("127.0.0.1", 0, live_updates=False)
        httpd.app_host._write_fn = insert_here
        self.hosts.append(httpd.app_host)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.serving(httpd)
        return httpd

    def test_each_app_s_port_is_served_kept_across_a_restart_and_answers_for_its_app_alone(self):
        write_app(self.apps_dir, "other", named("other"))
        httpd = self.serve()
        origin = httpd.app_host.origin("notes")
        port = int(origin.rsplit(":", 1)[1])
        listed = {a["name"]: a["origin"] for a in json.loads(ask(httpd.server_port, "/api/apps")[1])["apps"]}
        self.assertEqual(listed["notes"], origin)
        self.assertEqual(ask(port, "/"), (200, b"<!doctype html><title>Notes</title>"))
        other = int(listed["other"].rsplit(":", 1)[1])
        self.assertNotEqual(other, port)
        self.assertEqual(ask(other, "/")[0], 200)
        self.assertEqual(ask(port, "/api/home")[0], 404)                       # nothing of the dashboard's
        self.assertEqual(ask(port, "/", host=f"rebound.example:{port}")[0], 403)
        self.assertEqual(ask(httpd.server_port, "/", host=f"notes.localhost:{httpd.server_port}")[0], 403)
        httpd.shutdown()
        httpd.server_close()
        again = self.serve()                                                   # the dashboard started again
        self.assertEqual(again.app_host.origin("notes"), origin)
        self.assertEqual(ask(port, "/"), (200, b"<!doctype html><title>Notes</title>"))

    def test_an_app_found_after_the_dashboard_started_is_served_on_a_port_of_its_own(self):
        httpd = self.serve()
        write_app(self.apps_dir, "late", named("late"))
        self.assertIn("late", httpd.app_host.find()["added"])
        port = int(httpd.app_host.origin("late").rsplit(":", 1)[1])
        end = time.time() + 10
        while True:                                     # (served once the server's loop has taken it up)
            try:
                got = ask(port, "/")
                break
            except OSError:
                if time.time() > end:
                    raise
                time.sleep(0.05)
        self.assertEqual(got[0], 200)


if __name__ == "__main__":
    unittest.main()
