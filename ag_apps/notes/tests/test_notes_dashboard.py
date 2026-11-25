"""Notes against a real dashboard (application_layer.testing): installed from this folder, its backend a process of its
own, started by the dashboard as it is first needed -- an agent's tool call goes to it and the change is told to the
instance's panels; its panel's routes reach it on the app's own origin; a picture it keeps is served from its data
folder by the dashboard, ranges and all."""
import os
import struct
import unittest
import zlib

from notes_backend import FOLDER  # noqa: E402 - (puts the app's folder on the path)

from application_layer.testing import Dashboard, HomeBase  # noqa: E402


def png(w=3, h=2):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    rows = b"".join(b"\x00" + b"\x7f" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


class DashboardTest(HomeBase):
    def setUp(self):
        super().setUp()
        self.d = Dashboard(apps=[FOLDER]).within(self)
        self.inst = self.d.open("notes", "g")

    def test_its_process_answers_an_agents_tool_and_its_panels_are_told_in_order(self):
        sub, leave = self.d.host.subscribe("notes", self.inst, [])          # a panel open
        self.addCleanup(leave)
        got = self.d.post("/api/apps/call", {"app": "notes", "gatherer": "g", "instance": self.inst.id, "tool": "add",
                                             "args": {"title": "Plans", "markdown": "- [ ] ship it"}})
        self.assertFalse(got["isError"], got)
        self.assertTrue(got["content"][0]["text"].startswith("# Plans   (page "))
        kind, told = sub.queue.get(timeout=10)
        self.assertEqual((kind, told["version"], [o["op"] for o in told["ops"]]), ("message", 1, ["page.new"]))
        self.assertIsNotNone(self.d.host.backend("notes").process.pid)                 # a process of its own
        state = self.d.app_get("notes", self.inst, "state")
        self.assertEqual([p["title"] for p in state["pages"]], ["Plans"])
        status, got, _ = self.d.app_ask("notes", self.inst, "POST", "ops", {"by": "p-one", "ops": [
            {"op": "page.set", "page": state["pages"][0]["id"], "title": "Plans, renamed"}]})
        self.assertEqual((status, got), (200, {"version": 2}))
        while True:                                       # told after the agent's, never before
            kind, told = sub.queue.get(timeout=10)
            if kind == "message":
                break
        self.assertEqual((told["version"], told["by"]), (2, "p-one"))

    def test_a_picture_it_keeps_is_served_from_its_data_folder(self):
        status, kept, _ = self.d.app_ask("notes", self.inst, "POST", "image", png(5, 4),
                                         headers={"Content-Type": "image/png"})
        self.assertEqual((status, kept["w"], kept["h"]), (200, 5, 4))
        status, body, headers = self.d.app_ask("notes", self.inst, "GET", f"file/{kept['file']}",
                                               headers={"Range": "bytes=0-7"})
        self.assertEqual((status, body), (206, b"\x89PNG\r\n\x1a\n"))
        self.assertIn("sandbox", headers.get("content-security-policy", ""))
        self.assertTrue(os.path.isfile(os.path.join(self.d.host.data_folder("notes"), "files", kept["file"])))
        status, _, _ = self.d.app_ask("notes", self.inst, "GET", "file/../g.json")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
