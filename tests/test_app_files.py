"""The Files app (ag_apps/files/) and the LaTeX editor (ag_apps/latex/), the two apps the Editor was split into: what
each is (its tools, the files it takes, the Editor's instances it takes over: `replaces`, which the host's own tests
check on the test apps, test_app_replaces.py). Their file editing is application_layer.app_kit.fileedit's, tested
through the LaTeX editor (test_app_latex.py) and the Files app (test_dashboard_editor*.py)."""
import http.client
import json
import os
import sys
import threading
import time
import unittest
import unittest.mock
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from application_layer import app_kit  # noqa: E402
from application_layer.dashboard import app_host, server  # noqa: E402
from application_layer.app_kit import Caller  # noqa: E402
from test_dashboard import HomeBase  # noqa: E402
from test_dashboard_app_host import insert_here  # noqa: E402
import socket_mode  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class ManifestTest(unittest.TestCase):
    def test_files_shows_files_for_any_agent_the_latex_editor_edits_live_its_sources_first(self):
        files, latex = (app_kit.load(os.path.join(ROOT, "ag_apps", n)) for n in ("files", "latex"))
        self.assertEqual([t.name for t in files.tools], ["open"])            # its agents edit with their own tools
        self.assertEqual([t.name for t in latex.tools], ["read", "edit", "write", "open", "preview_show",
                                                         "preview_set", "preview_run", "preview_stop", "preview_clear"])
        self.assertEqual([(h.intent, h.types) for h in files.handles], [("open-file", ())])
        self.assertEqual([(h.intent, h.types) for h in latex.handles], [("open-file", ("text/x-tex", "text/x-bibtex"))])
        self.assertEqual((files.replaces, latex.replaces), (("editor",), ("editor",)))
        self.assertEqual((files.access, files.agent.offered, files.capabilities.edit_guard), ("group", False, False))
        self.assertEqual((latex.access, latex.agent.offered, latex.capabilities.edit_guard), ("task", True, True))
        self.assertEqual((files.on_task, latex.on_task), ("folder", "join"))   # "+": Files at the actor's directory
        for m in (files, latex):
            self.assertTrue(m.capabilities.docs and m.capabilities.message_actors)
            self.assertEqual(m.instances, "many")
            self.assertNotIn("editor_", m.instructions)
        self.assertNotIn("preview", files.instructions)

    def test_both_open_files_by_link_a_path_written_with_no_app_in_files(self):
        files, latex = (app_kit.load(os.path.join(ROOT, "ag_apps", n)) for n in ("files", "latex"))
        self.assertEqual([(k.form, k.paths) for k in files.links], [(app_kit.links.FILE_FORM, True),
                                                                     ("folder/<path...>", False)])
        self.assertEqual([(k.form, k.paths) for k in latex.links], [(app_kit.links.FILE_FORM, False)])
        self.assertEqual(files.to_dict()["links"][0]["paths"], True)       # as the page reads it
        self.assertIn("ag://files/file/", files.told())                   # every agent of the group told how
        self.assertIn("ag://files/folder/", files.told())                 # and how to link a folder
        self.assertEqual(files.links[1].match("folder/Users/me/app/src"), {"path": "Users/me/app/src"})
        base = {"name": "a", "label": "A", "version": "1", "panel": {"entry": "index.html"}}
        with self.assertRaises(app_kit.ManifestError):                    # `paths`: for the file form only
            app_kit.parse({**base, "links": [{"form": "page/<id>", "paths": True}]})

class PlainTest(HomeBase):
    """A file open plain in the Files app, through the dashboard's server: read with its version (edit/text), saved
    whole (edit/put) -- refused, 409, over a change made on disk since, unless forced -- and the listing's writers in the
    window the panel asks (since)."""

    def setUp(self):
        super().setUp()
        self.root = os.path.realpath(self.tmp.name)
        self.file = os.path.join(self.root, "notes.md")
        with open(self.file, "w") as fh:
            fh.write("one\ntwo\n")
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False)
        self.httpd.app_host._write_fn = insert_here
        self.hosts.append(self.httpd.app_host)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.serving(self.httpd)
        self.port = self.httpd.server_port
        self.inst = self.httpd.app_host.open("files", "g", self.root)
        self.q = f"gatherer=g&instance={self.inst.id}"

    def at(self, path, method="GET", body=None):
        origin = self.httpd.app_host.origin("files")                   # its own port (app_ports.py)
        port = int(origin.rsplit(":", 1)[1])
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        headers = {"Host": f"127.0.0.1:{port}"}
        if body is not None:
            headers["Origin"] = origin
        conn.request(method, f"{path}{'&' if '?' in path else '?'}{self.q}", json.dumps(body) if body is not None else None,
                     headers)
        r = conn.getresponse()
        got = json.loads(r.read() or b"{}")
        conn.close()
        return r.status, got

    def text(self, have=""):
        return self.at(f"/api/edit/text?path={urllib.parse.quote(self.file)}&root=/&have={have}")[1]

    def test_read_with_its_version_saved_whole_and_not_over_a_change_made_since(self):
        got = self.text()
        self.assertEqual(got["text"], "one\ntwo\n")
        self.assertEqual(self.text(got["version"]), {"version": got["version"], "same": True})   # unchanged: no text
        status, put = self.at("/api/edit/put", "POST", {"path": self.file, "root": "/", "text": "one\n2\n",
                                                        "base": got["version"]})
        self.assertEqual(status, 200)
        with open(self.file) as fh:
            self.assertEqual(fh.read(), "one\n2\n")
        time.sleep(0.01)
        with open(self.file, "w") as fh:                         # an actor's change, on disk
            fh.write("one\n2\nthree\n")
        status, refused = self.at("/api/edit/put", "POST", {"path": self.file, "root": "/", "text": "mine\n",
                                                            "base": put["version"]})
        self.assertEqual(status, 409)
        self.assertIn("changed on disk", refused["error"])
        with open(self.file) as fh:
            self.assertEqual(fh.read(), "one\n2\nthree\n")   # kept
        self.assertEqual(self.text(put["version"])["text"], "one\n2\nthree\n")
        status, _ = self.at("/api/edit/put", "POST", {"path": self.file, "root": "/", "text": "mine\n",
                                                      "base": put["version"], "force": True})   # the reader's Keep mine
        self.assertEqual(status, 200)
        with open(self.file) as fh:
            self.assertEqual(fh.read(), "mine\n")
        os.remove(self.file)
        self.assertEqual(self.text(), {"version": None, "missing": True})
        status, _ = self.at("/api/edit/put", "POST", {"path": self.file, "root": "/", "text": "back\n", "base": None})
        self.assertEqual(status, 200)                            # Save restores a file deleted on disk

    def test_a_folder_is_said_to_be_one_and_shown_by_files_open(self):
        """A link to a folder (or a plain path an agent wrote to one) is shown in the panel's tree: edit/about says it is a
        folder, and files_open shows one too, at no line."""
        src = os.path.join(self.root, "src")
        os.mkdir(src)
        status, got = self.at(f"/api/edit/about?path={urllib.parse.quote(src)}&root=/")
        self.assertEqual((status, got["kind"], got["real"]), (200, "folder", src))
        self.assertEqual(self.at(f"/api/edit/about?path={urllib.parse.quote(self.file)}&root=/")[1]["kind"], "text")
        host = self.httpd.app_host
        with unittest.mock.patch.object(host, "panels_of", return_value=1), \
                unittest.mock.patch.object(host, "tell") as told:
            shown = host.call("files", self.inst, "open", {"path": src + "/", "line": 7}, Caller(gatherer="g"))
            missing = host.call("files", self.inst, "open", {"path": src + "/gone"}, Caller(gatherer="g"))
        self.assertFalse(shown.is_error, shown.content)
        self.assertEqual(told.call_args.args[1], {"show": {"path": src, "line": 0}})   # a folder has no lines
        self.assertTrue(missing.is_error)
        self.assertIn("no such file or folder", missing.content[0]["text"])

    @socket_mode.in_process('files.writers, faked')
    def test_the_listing_s_writers_are_those_of_the_window_asked(self):
        from agent_layer.log import files                  # (AgentAPI's `writers`, for the Files app's listing)
        now = time.time()
        found = {"notes.md": [{"gatherer": "g", "channel": "c1", "at": now - 1200, "how": "modified"}]}   # by its path in it
        asked = []

        def writers(dirs, since):
            asked.append(since)
            return {p: [w for w in ws if w["at"] >= since] for p, ws in found.items()}
        with unittest.mock.patch.object(files, "writers", writers):
            ten = self.at(f"/api/edit/list?dir={urllib.parse.quote(self.root)}&root=/&since={int(now - 600)}")[1]
            half = self.at(f"/api/edit/list?dir={urllib.parse.quote(self.root)}&root=/")[1]
        names = lambda got: [e["name"] for e in got["entries"] if e.get("writers")]   # noqa: E731
        self.assertEqual((names(ten), names(half)), ([], ["notes.md"]))   # 20 min ago: in the half hour, not the 10 min
        self.assertEqual(int(asked[0]), int(now - 600))


if __name__ == "__main__":
    unittest.main()
