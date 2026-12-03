"""A panel's own connection (application_layer/server/api/panel_socket.py): a WebSocket on its app's own port at
/_galaxia/ws, accepted only from that app's origin, for an instance of it open in the group its query names; galaxia_app's
protocol over it -- the hellos, each call checked and served by the one function a backend's calls go through
(apps/calls.py's `serve`, side "panel": an answer, a refusal, a stream and its cancel, bytes in a frame of their own);
a tool its panel answers asked of it as a
`panel_tool` call; what its backend tells its panels on each ui.on_message stream; and a handler's call the page hands
it (the system tier's apps.handle, on the page's own connection)."""
import http.client
import json
import os
import socket
import sys
import threading
import time
import types
import unittest
import unittest.mock
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wsproto import ConnectionType, WSConnection  # noqa: E402
from wsproto.events import (AcceptConnection, BytesMessage, CloseConnection, Ping, RejectConnection,  # noqa: E402
                            Request, TextMessage)

from application_layer.server.app_backend import AppError, Caller  # noqa: E402
from application_layer.server import server  # noqa: E402
from application_layer.server.apps import calls  # noqa: E402
from galaxia_interface import definition  # noqa: E402
from galaxia_interface.protocol import Streamed  # noqa: E402
from test_platform_app_host import NOTES, HostBase, insert_here, write_app  # noqa: E402
from application_layer.testing.system import System  # noqa: E402


class Panel:
    """A panel's connection, by hand: what it is sent read one message at a time (its bytes put back in place)."""

    def __init__(self, port: int, query: str, origin: str, host=None, path="/_galaxia/ws"):
        host = host or f"127.0.0.1:{port}"
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=10)
        self.ws = WSConnection(ConnectionType.CLIENT)
        extra = [(b"origin", origin.encode())] if origin else []
        self.sock.sendall(self.ws.send(Request(host=host, target=f"{path}?{query}", extra_headers=extra)))
        self.got, self.text, self.blob, self.held, self.closed, self.accepted = deque(), "", b"", None, None, None
        self._until(lambda: self.accepted is not None or self.closed is not None)

    def _until(self, done):
        while not done():
            try:
                data = self.sock.recv(1 << 20)
            except OSError:
                data = b""
            self.ws.receive_data(data or None)
            for ev in self.ws.events():
                if isinstance(ev, AcceptConnection):
                    self.accepted = True
                elif isinstance(ev, RejectConnection):
                    self.accepted = False
                elif isinstance(ev, TextMessage):
                    self.text += ev.data
                    if ev.message_finished:
                        m, self.text = json.loads(self.text), ""
                        if m.get("bytes"):
                            self.held = m
                        else:
                            self.got.append(m)
                elif isinstance(ev, BytesMessage):
                    self.blob += bytes(ev.data)
                    if ev.message_finished:
                        m, blob, self.held, self.blob = self.held, self.blob, None, b""
                        m.pop("bytes")
                        self.got.append(panel_socket_unpack(m, blob))
                elif isinstance(ev, Ping):
                    self.sock.sendall(self.ws.send(ev.response()))
                elif isinstance(ev, CloseConnection):
                    self.closed = ev.code
                    return
            if not data:
                self.closed = self.closed or -1
                return

    def next(self):
        self._until(lambda: self.got or self.closed is not None)
        return self.got.popleft() if self.got else None

    def until(self, test):
        while (m := self.next()) is not None:
            if test(m):
                return m
        return None

    def say(self, value: dict, blob: bytes = b""):
        if blob:
            value = {**value, "bytes": len(blob)}
        self.sock.sendall(self.ws.send(TextMessage(data=json.dumps(value))))
        if blob:
            self.sock.sendall(self.ws.send(BytesMessage(data=blob)))

    def hello(self, protocol="1.0"):
        self.say({"hello": {"protocol": protocol, "library": "test"}})
        return self.next()

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def panel_socket_unpack(m, blob):
    from application_layer.server.api import panel_socket
    return panel_socket.unpack(m, blob)


class PanelSocketTest(HostBase):
    def setUp(self):
        super().setUp()
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        self.httpd.app_host._write_fn = insert_here
        self.hosts.append(self.httpd.app_host)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.serving(self.httpd)
        self.h = self.httpd.app_host
        self.origin = self.h.origin("notes")
        self.port = int(self.origin.rsplit(":", 1)[1])
        self.inst = self.h.open("notes", "g", self.folder)
        self.query = f"gatherer=g&instance={self.inst.id}"

    def panel(self, **kw) -> Panel:
        p = Panel(self.port, kw.pop("query", self.query), kw.pop("origin", self.origin), **kw)
        self.addCleanup(p.close)
        return p

    def test_only_the_app_s_own_panel_connects_and_it_names_its_instance(self):
        dash = f"http://127.0.0.1:{self.httpd.server_port}"
        for kw in ({"origin": dash}, {"origin": ""}, {"origin": "http://127.0.0.1:1"},   # the platform's, none, another
                   {"host": f"evil.example:{self.port}"},                               # a name rebound to this machine
                   {"query": "gatherer=g&instance=0000000000000000"},                   # no such instance
                   {"query": f"gatherer=other&instance={self.inst.id}"},                # nor there
                   {"path": "/api/ws"}):                                                # not its path
            with self.subTest(**kw):
                self.assertFalse(self.panel(**kw).accepted)
        platform_port = Panel(self.httpd.server_port, self.query, self.origin, path="/_galaxia/ws")
        self.addCleanup(platform_port.close)
        self.assertFalse(platform_port.accepted)                     # on the platform's own port: none
        p = self.panel()
        self.assertTrue(p.accepted)
        hello = p.hello()["hello"]
        self.assertEqual(hello["protocol"], "%d.%d" % definition.PROTOCOL)
        self.assertIn("agents.send", hello["calls"])
        self.assertIn("ui.on_message", hello["calls"])
        self.assertNotIn("panels.tell", hello["calls"])               # the backend's alone
        self.assertTrue(hello["conn"])

    def test_another_major_of_the_protocol_is_refused(self):
        p = self.panel()
        self.assertIn("refused", p.hello("2.0")["hello"])
        self.assertIsNotNone(p.until(lambda m: False) or p.closed)

    def test_each_call_is_served_as_a_panel_s_by_the_one_serve(self):
        asked, cancelled, panels = [], [], set()

        def serve(host, app, call, args, incoming=None, side="backend", seat=None, panel=None):
            asked.append((app, args.get("instance"), call, {k: v for k, v in args.items() if k != "instance"}, side))
            panels.add(panel)                              # (the panel's connection's id: its tool calls' caller.panel)
            if call == "agents.interrupt":
                raise AppError("Notes may not message its agents", 403)
            if call == "events.subscribe":
                stop = threading.Event()

                def items():
                    yield {"row_id": 1}
                    stop.wait(5)
                return Streamed(items(), lambda: (cancelled.append(incoming.cancelled.is_set()), stop.set()))
            if call == "docs.edit":
                return {"got": args["update"]}
            return {"echo": {k: v for k, v in args.items() if k != "instance"}}
        with unittest.mock.patch.object(calls, "serve", serve):
            p = self.panel()
            conn = p.hello()["hello"]["conn"]
            p.say({"id": 1, "call": "agents.send", "args": {"channel": "c1", "text": "hi"}})
            self.assertEqual(p.next(), {"reply": 1, "value": {"echo": {"channel": "c1", "text": "hi"}}})
            self.assertEqual(panels, {conn})                    # each call served as this panel's
            p.say({"id": 3, "call": "agents.interrupt", "args": {"channel": "c1"}})
            self.assertEqual(p.next(), {"reply": 3, "error": "refused", "message": "Notes may not message its agents"})
            p.say({"id": 5, "call": "docs.edit", "args": {"path": "/a", "root": "/", "update": {"$bytes": [0, 3]}}},
                  b"\x01\x02\x03")
            self.assertEqual(p.next(), {"reply": 5, "value": {"got": b"\x01\x02\x03"}})   # bytes both ways
            p.say({"id": 7, "call": "events.subscribe", "args": {"types": ["notes.added"]}})
            self.assertEqual(p.next(), {"reply": 7, "stream": True})
            self.assertEqual(p.next(), {"stream": 7, "item": {"row_id": 1}})
            p.say({"cancel": 7})
            end = time.time() + 5
            while not cancelled and time.time() < end:
                time.sleep(0.02)
            self.assertEqual(cancelled, [True])                        # its cancel called, the call told it is
            p.say({"id": 9, "call": "ui.focus", "args": {"channel": "c1"}})
            self.assertEqual(p.next()["error"], "not_found")          # the page's, not the connection's
            p.say({"id": 11, "call": "panels.tell", "args": {"message": {}}})
            self.assertEqual(p.next()["error"], "not_found")          # the backend's alone
        self.assertEqual([a[2] for a in asked], ["agents.send", "agents.interrupt", "docs.edit", "events.subscribe"])
        self.assertEqual(asked[0][:2], ("notes", {"id": self.inst.id, "gatherer": "g"}))   # bound to its instance
        self.assertEqual({a[4] for a in asked}, {"panel"})                                # as a panel's

    def test_each_panel_and_the_backend_edit_a_live_file_from_a_seat_of_their_own(self):
        """A seat per connection, as a page is one: two panels of the same instance, and its backend's connection (one
        per instance; a restarted process another), are each an editor of their own of the shared files."""
        write_app(self.apps_dir, "pages", NOTES.replace('name = "notes"', 'name = "pages"').replace(
            "notes.added", "pages.added").replace('reads = ["user_message"]', 'reads = ["user_message"]\ndocs = true'))
        self.h.find()
        inst = self.h.open("pages", "g", self.folder)
        seats = []

        class Docs:
            def hold(self, path, root, conn, how):
                seats.append(conn)
                return {"held": how}
        self.h.docs = Docs()
        origin = self.h.origin("pages")
        port = int(origin.rsplit(":", 1)[1])
        one, two = (Panel(port, f"gatherer=g&instance={inst.id}", origin) for _ in range(2))
        for p in (one, two):
            self.addCleanup(p.close)
            p.hello()
        for n, p in enumerate((one, two, one)):
            p.say({"id": 2 * n + 1, "call": "docs.hold", "args": {"path": "/a/b.md", "root": "/a", "how": "ask"}})
            self.assertEqual(p.next(), {"reply": 2 * n + 1, "value": {"held": "ask"}})
        bound = {"instance": {"id": inst.id, "gatherer": "g"}, "path": "/a/b.md", "root": "/a", "how": "merge"}
        for serial in (7, 7, 8):                                       # its backend's connection, then a new one
            calls.serve(self.h, "pages", "docs.hold", dict(bound),
                        types.SimpleNamespace(conn=types.SimpleNamespace(serial=serial), cancelled=threading.Event()))
        self.assertEqual(seats[0], seats[2])                           # one panel: one seat
        self.assertEqual(len({seats[0], seats[1], seats[3], seats[5]}), 4)
        self.assertEqual(seats[3], seats[4])                           # the backend's connection: one seat per instance
        self.assertTrue(seats[0].startswith("panel:pages:"))
        self.assertTrue(seats[3].startswith("app:pages:7"))

    def test_its_calls_are_the_platform_s_own_checked_as_a_panel_s(self):
        self.h.attach("g", self.inst.id, "c1")
        p = self.panel()
        p.hello()
        p.say({"id": 1, "call": "agents.attached", "args": {}})
        self.assertEqual(p.next(), {"reply": 1, "value": ["c1"]})
        p.say({"id": 3, "call": "notices.send", "args": {"title": "Look"}})
        got = p.next()
        self.assertEqual((got["reply"], got["error"]), (3, "refused"))            # it asks no `notify`
        p.say({"id": 5, "call": "agents.send", "args": {"channel": "c1"}})
        self.assertEqual(p.next()["error"], "invalid")                             # its text missing

    def test_a_tool_its_panel_answers_is_asked_of_it_and_its_answer_is_the_call_s(self):
        self.h.may_use = lambda instance, caller: True                 # (who may use it: not this test's)
        p = self.panel()
        p.hello()
        got = []
        t = threading.Thread(target=lambda: got.append(self.h.call("notes", self.inst, "picked", {"why": "x"},
                                                                    Caller(channel="c1"))))
        t.start()
        asked = p.until(lambda m: m.get("call") == "panel_tool")
        self.assertEqual(asked["args"]["tool"], "picked")
        self.assertEqual(asked["args"]["args"], {"why": "x"})
        self.assertEqual(asked["id"] % 2, 0)                           # the platform's ids: even
        p.say({"reply": asked["id"], "value": {"content": [{"type": "text", "text": "the second row"}]}})
        t.join(10)
        self.assertEqual(got[0].content, [{"type": "text", "text": "the second row"}])

    def test_what_its_backend_tells_its_panels_comes_on_each_message_stream(self):
        p = self.panel()
        p.hello()
        p.say({"id": 1, "call": "ui.on_message", "args": {}})
        self.assertEqual(p.next(), {"reply": 1, "stream": True})
        self.h.tell(self.inst, {"said": "kept"})
        self.h.tell(self.inst, {"ag": "instance", "attached": []})     # the host's own word: the page's, not here
        self.h.tell(self.inst, {"said": "again"})
        self.assertEqual(p.next(), {"stream": 1, "item": {"said": "kept"}})
        self.assertEqual(p.next(), {"stream": 1, "item": {"said": "again"}})

    def post(self, path, body):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_port, timeout=10)
        conn.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        r = conn.getresponse()
        return r.status, json.loads(r.read() or b"{}")

    def test_the_page_hands_its_panel_an_intent_a_link_or_a_notice_on_its_connection(self):
        p = self.panel()
        conn = p.hello()["hello"]["conn"]
        w = {"group": "g", "id": self.inst.id}
        page = System(self.httpd.server_port)
        self.addCleanup(page.close)
        status, _ = page.ask("apps.handle", {**w, "panel": conn, "handler": "link",
                                             "args": {"form": "page/<id>", "values": {"id": "k"}}})
        self.assertEqual(status, 200)
        got = p.next()
        self.assertEqual((got["call"], got["args"]["values"]), ("link", {"id": "k"}))
        p.say({"reply": got["id"], "value": None})
        self.assertEqual(page.ask("apps.handle", {**w, "panel": "nosuch", "handler": "intent"})[0], 404)
        self.assertEqual(page.ask("apps.handle", {**w, "panel": conn, "handler": "panel_tool"})[0], 403)
        p.close()
        end = time.time() + 5
        while time.time() < end and page.ask("apps.handle", {**w, "panel": conn, "handler": "intent"})[0] != 404:
            time.sleep(0.05)                                           # gone with its panel
        self.assertEqual(page.ask("apps.handle", {**w, "panel": conn, "handler": "intent"})[0], 404)


if __name__ == "__main__":
    unittest.main()
