"""A home's first run (application_layer/installer/first_run.py; DESIGN.md, "Apps: plan" E): the apps of Galaxia's
index marked `default` installed from git in the background as `ag dashboard` starts on a home that never had them,
end to end through the Apps page's API -- the index the test's (GALAXIA_APPS_INDEX), its sources file:// repositories of
the test apps (tests/apps/), never GitHub: the dashboard answers at once, each app said installing, then installed or
failed with why, a failed one retried; the home's mark written once every default was tried, so one uninstalled after is
not installed again; what an app kept before, in <home>/apps/<name>/data, copied into its data folder; <home>/apps/,
actor-gatherer's, left as it was.

GALAXIA_FIRST_RUN_CLONES, set to a folder of clones of the apps' repositories (galaxia-<app>), runs the same first
run on those (`FirstRunOfTheSevenTest`): Galaxia's own apps installed as a new home installs them, but from those
clones -- never from GitHub. Skipped without it."""

import http.client
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from application_layer.installer import finding, installing  # noqa: E402
from application_layer.installer import first_run  # noqa: E402
from application_layer.server import server  # noqa: E402
from application_layer.testing import HomeBase, write_app  # noqa: E402
from application_layer.testing.apps import insert_here  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLONES_ENV = "GALAXIA_FIRST_RUN_CLONES"
SEVEN = ("browser", "docwriter", "files", "latex", "notes", "paper_news", "slack", "terminal")

#: Galaxia's own apps of the screen's own places (a system slot: Chat's agent pane, the Monitor's overlay,
#: Notifications' corner, Groups' overlay, the Launcher's new tab, the Sidebar's side): the page's, not in the app
#: manager's catalog (the app host's `offered`).
SLOTTED = {"chat", "monitor", "notifications", "groups", "launcher", "sidebar"}


def git_repo(folder: str) -> str:
    """`folder` made a git repository of one commit -> its file:// URL, as Galaxia's index names an app's."""
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t"}
    for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "first"]):
        subprocess.run(["git", *args], cwd=folder, env=env, check=True, capture_output=True)
    return "file://" + folder


class FirstRunBase(HomeBase):
    def setUp(self):
        super().setUp()
        self.index = os.path.join(self.tmp.name, "index.toml")
        env = unittest.mock.patch.dict(os.environ, {installing.INDEX_ENV: self.index, finding.PATH_ENV: "",
                                                    "PYTHONPATH": ROOT})
        env.start()
        self.addCleanup(env.stop)
        self.httpd = None

    def write_index(self, entries) -> None:
        with open(self.index, "w") as fh:
            for name, source, default in entries:
                fh.write(f'[[apps]]\nname = "{name}"\nlabel = "{name.title()}"\nsource = "{source}"\n'
                         f'default = {"true" if default else "false"}\n\n')

    def start(self):
        """A dashboard on the home, as `ag dashboard` starts one: its first run with it."""
        if self.httpd is not None:
            self.stop()
        self.httpd = server.serve("127.0.0.1", 0, live_updates=False, first_run=True)
        self.httpd.app_host._write_fn = insert_here
        import threading
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.serving(self.httpd)
        return self.httpd

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.httpd = None

    def api(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.httpd.server_port, timeout=60)
        conn.request(method, path, json.dumps(body) if body is not None else None,
                     {"Host": f"127.0.0.1:{self.httpd.server_port}", "Content-Type": "application/json"})
        r = conn.getresponse()
        raw = r.read()
        conn.close()
        return r.status, (json.loads(raw) if raw[:1] in (b"{", b"[") else raw)

    def catalog(self) -> dict:
        status, got = self.api("GET", "/api/apps/catalog")
        self.assertEqual(status, 200, got)
        return got

    def settled(self, names, seconds: float = 60.0) -> dict:
        """The catalog once each of `names` is installed, or failed: {name: "installed" | "failed: why"}."""
        end = time.time() + seconds
        while True:
            got = self.catalog()
            out = {a["name"]: "installed" for a in got["installed"]}
            out.update({a["name"]: f"failed: {a['error']}" for a in got["available"] if a["state"] == "failed"})
            if all(n in out for n in names) or time.time() > end:
                return {n: out.get(n, "?") for n in names}
            time.sleep(0.1)


class FirstRunTest(FirstRunBase):
    def setUp(self):
        super().setUp()
        repos = os.path.join(self.tmp.name, "repos")
        self.notepad = git_repo(shutil.copytree(os.path.join(ROOT, "tests", "apps", "notepad"),
                                                os.path.join(repos, "galaxia-notepad")))
        self.shelf = git_repo(shutil.copytree(os.path.join(ROOT, "tests", "apps", "shelf"),
                                              os.path.join(repos, "galaxia-shelf")))
        self.ghost = os.path.join(repos, "galaxia-ghost")                     # not there: its clone fails
        self.write_index([("notepad", self.notepad, True), ("shelf", self.shelf, True),
                          ("ghost", "file://" + self.ghost, True), ("extra", self.shelf, False)])
        # a home where Notepad was an app before (its data where it kept it then), and actor-gatherer's app of its own
        self.before = os.path.join(self.home, "apps")
        os.makedirs(os.path.join(self.before, "notepad", "data"))
        with open(os.path.join(self.before, "notepad", "data", "notes.txt"), "w") as fh:
            fh.write("- milk\n")
        write_app(self.before, "theirs", 'name = "theirs"\nlabel = "Theirs"\nversion = "1"\ndescription = "x"\n')

    def listing(self, folder):
        return sorted(os.path.relpath(os.path.join(d, f), folder) for d, _, fs in os.walk(folder) for f in fs)

    def test_the_defaults_installed_in_the_background_failures_said_and_retried_and_never_again(self):
        was = self.listing(self.before)
        t = time.time()
        self.start()
        self.assertEqual(self.api("GET", "/api/home")[0], 200)                  # usable at once
        self.assertLess(time.time() - t, 30)
        states = {a["name"]: a["state"] for a in self.catalog()["available"]}
        self.assertEqual(states.get("extra"), "")                                # not a default: only listed
        self.assertTrue(set(states) - {"extra"} <= {"notepad", "shelf", "ghost"}, states)
        got = self.settled(["notepad", "shelf", "ghost"])
        self.assertEqual((got["notepad"], got["shelf"]), ("installed", "installed"))
        self.assertTrue(got["ghost"].startswith(f"failed: couldn't clone file://{self.ghost}")
                        or "no access" in got["ghost"] or "couldn't" in got["ghost"], got["ghost"])
        installed = {a["name"]: a for a in self.catalog()["installed"]}
        self.assertEqual({k: installed["notepad"][k] for k in ("origin", "kind", "source")},
                         {"origin": "home", "kind": "git", "source": self.notepad})
        self.assertEqual(sorted(set(installed) - set(finding.shipped())), ["notepad", "shelf"])   # actor-gatherer's own:
        #                                                                       not found (Galaxia's own apart: shipped)
        self.assertEqual({installed[n]["origin"] for n in set(finding.shipped()) - SLOTTED}, {"galaxia"})  # (Chat, the
        #                                                     Monitor: the screen's own places', the page's -- not listed)
        # the mark: every default tried, written once
        for _ in range(50):
            mark = first_run.read_mark(self.home)
            if mark.get("done"):
                break
            time.sleep(0.1)
        self.assertEqual({n: s["state"] for n, s in mark["apps"].items()},
                         {"notepad": "installed", "shelf": "installed", "ghost": "failed"})
        # what Notepad kept before: copied into its data folder as it first asks for it; actor-gatherer's left as it was
        data = self.httpd.app_host.data_folder("notepad")
        self.assertEqual(data, os.path.join(self.home, "galaxia", "apps", "notepad", "data"))
        with open(os.path.join(data, "notes.txt")) as fh:
            self.assertEqual(fh.read(), "- milk\n")
        self.assertEqual(self.listing(self.before), was)
        # the failed one: its repository there now, retried from Settings
        write_app(os.path.dirname(self.ghost), "galaxia-ghost",
                  'name = "ghost"\nlabel = "Ghost"\nversion = "1"\ndescription = "boo"\n')
        git_repo(self.ghost)
        from application_layer.server.apps import calls, compositor                 # (Settings' Retry: apps.retry)
        self.assertEqual(calls.serve(self.httpd.app_host, compositor.PRINCIPAL, "apps.retry", {"name": "ghost"},
                                     side="panel")["name"], "ghost")
        self.assertEqual(self.settled(["ghost"]), {"ghost": "installed"})
        self.assertEqual(first_run.read_mark(self.home)["apps"]["ghost"]["state"], "installed")
        # uninstalled by the user, then the dashboard started again: not installed again (its mark)
        self.assertEqual(self.api("POST", "/api/apps/uninstall", {"name": "shelf"})[0], 200)
        self.assertEqual({a["name"]: a["state"] for a in self.catalog()["available"]}, {"shelf": "", "extra": ""})
        self.start()
        time.sleep(1.0)
        got = self.catalog()
        self.assertNotIn("shelf", [a["name"] for a in got["installed"]])
        self.assertEqual({a["name"]: a["state"] for a in got["available"]}, {"shelf": "", "extra": ""})
        self.assertEqual(self.listing(self.before), was)

    def test_a_home_whose_first_run_was_cut_short_tries_again_and_finds_what_is_there(self):
        self.write_index([("notepad", self.notepad, True), ("shelf", self.shelf, True)])
        st = installing.stage(self.home, self.notepad)                          # installed before it was cut short
        installing.install(self.home, st.id)
        self.start()
        self.assertEqual(self.settled(["notepad", "shelf"]), {"notepad": "installed", "shelf": "installed"})
        for _ in range(50):
            if first_run.read_mark(self.home).get("done"):
                break
            time.sleep(0.1)
        self.assertEqual({n: s["state"] for n, s in first_run.read_mark(self.home)["apps"].items()},
                         {"notepad": "installed", "shelf": "installed"})

    def test_no_index_no_first_run_and_no_mark(self):
        os.environ[installing.INDEX_ENV] = ""                                    # Galaxia's test harness's
        self.start()
        self.assertEqual(self.catalog()["available"], [])
        self.assertEqual(first_run.read_mark(self.home), {})
        self.assertFalse(os.path.exists(os.path.join(self.home, "galaxia", "apps")))


@unittest.skipUnless(os.environ.get(CLONES_ENV), f"{CLONES_ENV}: a folder of clones of the apps' repositories")
class FirstRunOfTheSevenTest(FirstRunBase):
    """The apps of Galaxia's index (application_layer/installer/index.toml), installed by a new home's first run from
    clones of their repositories (GALAXIA_FIRST_RUN_CLONES: galaxia-<app> each) -- the index's own entries, their
    sources those clones -- and each backend started."""

    def test_the_index_s_apps_are_installed_and_run(self):
        os.environ.pop(installing.INDEX_ENV)
        clones = os.path.abspath(os.environ[CLONES_ENV])
        entries = installing.index()
        self.assertEqual(sorted(e["name"] for e in entries), sorted(SEVEN))
        self.write_index([(e["name"], "file://" + os.path.join(clones, "galaxia-" + e["name"].replace("_", "-")),
                           e["default"]) for e in entries])
        os.environ[installing.INDEX_ENV] = self.index
        self.start()
        self.assertEqual(self.api("GET", "/api/home")[0], 200)
        got = self.settled(SEVEN, seconds=900)
        self.assertEqual(got, {n: "installed" for n in SEVEN})
        installed = {a["name"]: a for a in self.catalog()["installed"]}
        for name in SEVEN:
            with self.subTest(app=name):
                self.assertEqual((installed[name]["origin"], installed[name]["kind"]), ("home", "git"))
                self.httpd.app_host.backend(name)                               # its backend starts
                self.assertIsNone(self.httpd.app_host.apps[name].failed)
        for name in ("docwriter", "slack"):                                     # those with dependencies: a venv
            self.assertTrue(os.path.isfile(os.path.join(self.home, "galaxia", "apps", name, ".venv", "bin", "python")))
        self.assertFalse(os.path.exists(os.path.join(self.home, "apps")))


if __name__ == "__main__":
    unittest.main()
