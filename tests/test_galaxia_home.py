"""Galaxia's data its own (DESIGN.md, "The end", step 13a): what the application keeps is in <home>/galaxia/
(application_layer/server/galaxia_home.py) -- its database (store.py), its files -- apart from actor-gatherer's
dashboard, which may share the home. The first time it runs on a home laid out as before, it copies in what it kept in
the dashboard's places, once, and never changes them: actor-gatherer's files are byte for byte as they were after
Galaxia's first run and use."""
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import unittest.mock
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agent_layer.api import where  # noqa: E402
from application_layer.server import (app_ports, app_schedules, app_settings, avatars, desktop, extracts,  # noqa: E402
                                      galaxia_home, hiding, saved, seen, store, tasks, titles)
from application_layer.server.application_side import ApplicationSide  # noqa: E402
from agent_layer.api.application import AgentsMoved, GroupMerged  # noqa: E402
from agent_layer.runtime import sessions  # noqa: E402

#: The dashboard's own database as actor-gatherer keeps it: the application's tables of before, among the agent
#: layer's (`sessions`, made as it makes it) and a table of agent branches no one keeps now; `saved` with the column it had once, `avatars`
#: without the one it has now.
OLD_TABLES = """
CREATE TABLE branches (session_id TEXT PRIMARY KEY, gatherer TEXT NOT NULL);
CREATE TABLE saved (gatherer TEXT NOT NULL, channel TEXT NOT NULL, at TEXT NOT NULL, folder INTEGER,
                    PRIMARY KEY (gatherer, channel));
CREATE TABLE seen (gatherer TEXT NOT NULL, channel TEXT NOT NULL, last REAL NOT NULL, at TEXT NOT NULL,
                   PRIMARY KEY (gatherer, channel));
CREATE TABLE avatars (gatherer TEXT NOT NULL, channel TEXT NOT NULL, avatar TEXT NOT NULL, at TEXT NOT NULL,
                      PRIMARY KEY (gatherer, channel));
CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, gatherer TEXT NOT NULL, name TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE tasked (gatherer TEXT NOT NULL, channel TEXT NOT NULL, task INTEGER NOT NULL, at TEXT NOT NULL,
                     PRIMARY KEY (gatherer, channel));
CREATE TABLE tasks_grouped (gatherer TEXT PRIMARY KEY, at TEXT NOT NULL);
CREATE TABLE hiding (gatherer TEXT PRIMARY KEY, choice TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE titles (gatherer TEXT PRIMARY KEY, title TEXT NOT NULL, at TEXT NOT NULL);
INSERT INTO branches VALUES ('c1', 'g');
INSERT INTO saved VALUES ('g', 'c1', '2026-01-01T00:00:00+00:00', 3);
INSERT INTO seen VALUES ('g', 'c1', 100.0, '2026-01-01T00:00:00+00:00');
INSERT INTO avatars VALUES ('g', 'c1', 'animals/fox', '2026-01-01T00:00:00+00:00');
INSERT INTO tasks (id, gatherer, name, at) VALUES (7, 'g', 'Review', 'then');
INSERT INTO tasks (id, gatherer, name, at) VALUES (9, 'g', 'Gone', 'then');
DELETE FROM tasks WHERE id = 9;
INSERT INTO tasked VALUES ('g', 'c1', 7, 'then'), ('g', 'app:n1', 7, 'then');
INSERT INTO tasks_grouped VALUES ('g', 'then');
INSERT INTO hiding VALUES ('quiet', 'hidden', 'then');
INSERT INTO titles VALUES ('g', 'Group G', 'then');
"""
#: The dashboard's folder as actor-gatherer keeps it: name -> its bytes.
OLD_FILES = {
    "app_settings.json": b'{"notes": {"agent": false, "settings": {"font": "serif"}}}',
    "app_schedules.json": b'{"paper_news/daily": {"ran": 1700000000.0}}',
    "app_ports.json": b'{"notes": 51234}',
    "desktop-token": b"the-old-token",
    "address.json": b'{"url": "http://127.0.0.1:4200", "pid": 1}',
    os.path.join("extracts", "0123456789ab.json"): json.dumps({
        "id": "0123456789ab", "gatherer": "g", "kind": "summary", "status": "done", "created": 1.0,
        "output": "what was done"}).encode(),
    os.path.join("views", "mine.js"): b"agDashboard.chatView({});\n",
    os.path.join("uploads", "pasted.png"): b"\x89PNG",
}


def lay_out_as_before(home: str) -> None:
    """`home` as actor-gatherer's dashboard keeps it (OLD_TABLES, OLD_FILES)."""
    os.makedirs(os.path.join(home, "dashboard"), exist_ok=True)
    conn = sqlite3.connect(os.path.join(home, "dashboard.db"))
    conn.executescript(sessions.SCHEMA + ";\n" + OLD_TABLES)
    conn.execute("INSERT INTO sessions (session_id, gatherer, harness, cwd, permission_mode, created_at, status) "
                 "VALUES ('c1', 'g', 'claude', '/', 'auto', 'then', 'stopped')")
    conn.commit()
    conn.close()
    for name, data in OLD_FILES.items():
        path = os.path.join(home, "dashboard", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)


def actor_gatherers(home: str) -> dict:
    """Every file of actor-gatherer's dashboard in `home` -- dashboard.db (and its journal files, if any) and everything
    under dashboard/ -- by its path: the hash of its bytes."""
    found = {}
    for name in os.listdir(home):
        if name.startswith("dashboard.db"):
            found[name] = None
    for folder, _, names in os.walk(os.path.join(home, "dashboard")):
        for name in names:
            found[os.path.relpath(os.path.join(folder, name), home)] = None
    for rel in found:
        with open(os.path.join(home, rel), "rb") as fh:
            found[rel] = hashlib.sha256(fh.read()).hexdigest()
    return found


class HomeTest(unittest.TestCase):
    """A home of the test's own, the agent layer (and so the application) pointed at it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "ag")
        self.was = where.point_at(self.home)
        self.addCleanup(where.point_at, self.was)
        self.addCleanup(self.tmp.cleanup)

    def again(self):
        """As a process that starts anew: what this one knows of the copy forgotten (the mark on disk is not)."""
        galaxia_home._copied.discard(self.home)

    def own(self, *parts):
        return os.path.join(self.home, "galaxia", *parts)

    def mark(self) -> dict:
        with open(self.own("copied.json"), encoding="utf-8") as fh:
            return json.load(fh)


class CopiedInTest(HomeTest):
    def test_a_home_laid_out_as_before_has_what_galaxia_kept_copied_into_its_own_folder_once(self):
        lay_out_as_before(self.home)
        self.assertEqual(titles.stored(), {})                                   # a read copies nothing
        self.assertFalse(os.path.exists(self.own()))
        copied = galaxia_home.copy_once()                                       # as a dashboard does as it starts
        self.assertEqual(sorted(self.mark()["copied"]), sorted(copied))
        self.assertEqual(sorted(copied), sorted(
            [f"dashboard.db: {t}" for t in ("saved", "seen", "avatars", "tasks", "tasked", "tasks_grouped", "hiding",
                                            "titles")]
            + ["dashboard/app_settings.json", "dashboard/app_schedules.json", "dashboard/app_ports.json",
               "dashboard/extracts/", "dashboard/views/"]))
        self.assertEqual(list(saved.stored()), ["g"])
        self.assertEqual(seen.stored(), {"g": {"c1": 100.0}})
        self.assertEqual(avatars.kept(), ({("g", "c1"): "animals/fox"}, {}))     # its line: none, given before lines
        self.assertEqual(hiding.stored(), {"quiet": "hidden"})
        self.assertEqual(tasks.of("g"), {"tasks": [{"id": 7, "name": "Review"}], "tasked": {"c1": 7, "app:n1": 7}})
        self.assertTrue(tasks.grouped("g"))
        self.assertEqual(tasks.add("g", "c2", ["c3"]), 10)                     # its ids go on after the last one made
        with store.reading() as conn:
            self.assertFalse(store.has(conn, "sessions") or store.has(conn, "branches"))   # the agent layer's: left
            self.assertNotIn("folder", store.columns(conn, "saved"))
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], store.SCHEMA_VERSION)
        with open(app_settings.path(), "rb") as fh:
            self.assertEqual(fh.read(), OLD_FILES["app_settings.json"])
        self.assertEqual(app_ports.kept(), {"notes": 51234})
        self.assertEqual(app_schedules.state_path(), self.own("app_schedules.json"))
        self.assertEqual([r["id"] for r in extracts.extracts("g")], ["0123456789ab"])
        self.assertEqual(galaxia_home.view_names(), ["mine.js"])
        for not_copied in ("desktop-token", "address.json", "uploads"):         # made anew, or named where they are
            self.assertFalse(os.path.exists(self.own(not_copied)), not_copied)
        self.assertNotEqual(desktop.app_token(), "the-old-token")

        # actor-gatherer's dashboard goes on with its own: what it keeps after is never copied in again
        conn = sqlite3.connect(os.path.join(self.home, "dashboard.db"))
        conn.execute("UPDATE titles SET title = 'Changed since'")
        conn.commit()
        conn.close()
        with open(os.path.join(self.home, "dashboard", "app_ports.json"), "w") as fh:
            fh.write('{"notes": 1, "slack": 2}')
        os.remove(self.own("app_ports.json"))
        self.again()
        self.assertEqual(galaxia_home.copy_once(), [])
        self.assertEqual(titles.stored(), {"g": "Group G"})
        self.assertEqual(app_ports.kept(), {})

    def test_what_galaxia_has_of_its_own_already_is_kept_and_the_rest_copied(self):
        """A home Galaxia ran on before it kept its data apart: its own folder there (its apps), none of the copies."""
        lay_out_as_before(self.home)
        os.makedirs(self.own("apps"))
        with open(self.own("app_settings.json"), "w") as fh:                   # (one of its own already)
            fh.write('{"mine": {"agent": true}}')
        self.assertIn("dashboard.db: saved", galaxia_home.copy_once(self.home))
        self.assertEqual(app_settings._read(), {"mine": {"agent": True}})
        self.assertEqual(app_ports.kept(), {"notes": 51234})

    def test_a_home_with_nothing_from_before_is_marked_and_nothing_is_made(self):
        os.makedirs(self.home)
        self.assertEqual(galaxia_home.copy_once(), [])
        self.assertIsNone(seen.stored())                                        # "never kept": no table made
        self.assertEqual(self.mark()["copied"], [])
        self.assertEqual(set(os.listdir(self.own())) - {".copying"}, {"copied.json"})   # (and the copy's lock)

    def test_no_home_no_copy_and_no_mark_till_there_is_one(self):
        self.assertEqual(galaxia_home.copy_once(), [])
        self.assertFalse(os.path.exists(self.home))
        lay_out_as_before(self.home)                                             # (made since, by actor-gatherer)
        self.assertIn("dashboard.db: titles", galaxia_home.copy_once())
        self.assertEqual(titles.stored(), {"g": "Group G"})

    def test_a_copy_that_fails_is_said_and_tried_again_by_the_next_process(self):
        lay_out_as_before(self.home)
        with unittest.mock.patch.object(store, "copy_in", side_effect=sqlite3.OperationalError("database is locked")), \
                unittest.mock.patch("sys.stderr") as said:
            self.assertEqual(galaxia_home.copy_once(self.home), [])
        self.assertIn("database is locked", "".join(c.args[0] for c in said.write.call_args_list))
        self.assertFalse(os.path.exists(self.own("copied.json")))
        self.assertEqual(galaxia_home.copy_once(), [])                          # (not again in this process)
        self.again()
        self.assertIn("dashboard.db: titles", galaxia_home.copy_once())
        self.assertEqual(titles.stored(), {"g": "Group G"})

    def test_two_threads_copy_it_once(self):
        lay_out_as_before(self.home)
        got, threads = [], [threading.Thread(target=lambda: got.append(galaxia_home.copy_once(self.home)))
                            for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(len(g) > 0 for g in got), [False, False, False, True])


class UntouchedTest(HomeTest):
    """Actor-gatherer's files, byte for byte as they were, after Galaxia's first run and use."""

    def test_the_application_s_first_run_and_use_leave_actor_gatherer_s_files_as_they_were(self):
        lay_out_as_before(self.home)
        before = actor_gatherers(self.home)
        self.assertTrue(galaxia_home.copy_once())                               # its first run
        # every record the application keeps, written; every file of its own, too
        saved.choose("g", "c2", True)
        saved.choose("g", "c1", False)
        seen.look([["g", "c1", 200.0], ["g", "c2", 1.0]])
        titles.give("g", "Renamed")
        titles.give("h", "Group H")
        hiding.choose("quiet", "")
        hiding.choose("g", "shown")
        tid = tasks.add("g", "c1", ["c2"])
        tasks.rename("g", tid, "Now")
        tasks.take_out("g", ["app:n1"])
        avatars.assign({"gatherers": [{"name": "g", "agents": [{"channel": "c1"}, {"channel": "c2"}]}]})
        side = ApplicationSide()
        side.groups_changed(AgentsMoved(source="g", group="h", items=("c2",), agents=("c2",), apps=()))
        side.groups_changed(GroupMerged(source="h", group="g", folder=1, agents=("c2",), apps=()))
        side.agent_discarded("g", "c2")
        app_settings.choose("notes", True)
        app_ports.keep("slack", 51235)
        desktop.app_token()
        galaxia_home.save_upload("image/png", "iVBORw0K")
        galaxia_home.forget_address(galaxia_home.write_address("http://127.0.0.1:1"), "http://127.0.0.1:1")
        s = app_schedules.Schedules(host=None, threads=False)
        self.assertEqual(s.state, {"paper_news/daily": {"ran": 1700000000.0}})
        s.state["paper_news/daily"] = {"ran": 1800000000.0}
        s._save()
        self.assertEqual(actor_gatherers(self.home), before)
        self.assertEqual(titles.stored(), {"g": "Renamed"})                     # (h merged into g: its title gone)

    def test_a_dashboard_s_first_run_and_use_leave_actor_gatherer_s_files_and_records_as_they_were(self):
        """A dashboard serving the home, its pages' writes made by their routes. The agent layer keeps its own tables in
        dashboard.db (its sessions, folders, ...): the file may change by them, the application's rows never."""
        from ag.ag_harness.store import paths
        from application_layer.testing.home import point_at
        from application_layer.server import server
        lay_out_as_before(self.home)
        self.addCleanup(setattr, paths, "TRACE_DIR", paths.TRACE_DIR)
        self.addCleanup(setattr, paths, "AG_HOME", paths.AG_HOME)
        point_at(self.home)                                                     # ag's paths too
        before = actor_gatherers(self.home)
        rows_before = self.applications_rows()
        httpd = server.serve("127.0.0.1", 0, live_updates=False)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{httpd.server_port}"
            for path, body in (("/api/title", {"gatherer": "g", "title": "From Galaxia"}),
                               ("/api/saved", {"gatherer": "g", "channel": "c2", "saved": True}),
                               ("/api/seen", {"seen": [["g", "c1", 300.0]]}),
                               ("/api/hiding", {"gatherer": "quiet", "choice": "shown"})):
                req = urllib.request.Request(url + path, data=json.dumps(body).encode(), method="POST",
                                             headers={"Content-Type": "application/json", "Origin": url})
                with urllib.request.urlopen(req, timeout=30) as answer:
                    self.assertEqual(answer.status, 200, path)
            with urllib.request.urlopen(url + "/api/home", timeout=30) as answer:
                self.assertEqual(json.load(answer)["home"], self.home)
        finally:
            httpd.shutdown()
            httpd.server_close()
        self.assertEqual(titles.stored(), {"g": "From Galaxia"})
        self.assertIn("dashboard.db: titles", self.mark()["copied"])            # copied as it started
        after = actor_gatherers(self.home)
        self.assertEqual({k: v for k, v in after.items() if not k.startswith("dashboard.db")},
                         {k: v for k, v in before.items() if not k.startswith("dashboard.db")})
        self.assertEqual(self.applications_rows(), rows_before)

    def applications_rows(self) -> dict:
        """The application's tables of before in actor-gatherer's dashboard.db: {table: its rows}."""
        conn = sqlite3.connect(f"file:{os.path.join(self.home, 'dashboard.db')}?mode=ro", uri=True)
        try:
            return {t: sorted(conn.execute(f"SELECT * FROM {t}").fetchall())
                    for t in ("saved", "seen", "avatars", "tasks", "tasked", "tasks_grouped", "hiding", "titles")}
        finally:
            conn.close()


class AgFindsGalaxiaTest(HomeTest):
    """Galaxia's copy of ag finds Galaxia's dashboard by the address it keeps in its own folder (galaxia_home's
    `write_address`) -- `ag actors` and agapps outside an agent (no AG_DASHBOARD), `ag home merge`'s check that nothing
    uses the home -- never by actor-gatherer's, <home>/dashboard/address.json, which names its own dashboard."""

    def test_ag_reads_the_address_galaxia_writes_and_not_actor_gatherer_s(self):
        from ag.ag_harness.store import merge, paths
        from ag.cli import actors
        from ag.cli.pylib import agapps
        from application_layer.testing.home import point_at
        self.addCleanup(setattr, paths, "TRACE_DIR", paths.TRACE_DIR)
        self.addCleanup(setattr, paths, "AG_HOME", paths.AG_HOME)
        point_at(self.home)                                                     # ag's paths too (merge's)
        os.makedirs(os.path.join(self.home, "dashboard"))
        with open(os.path.join(self.home, "dashboard", "address.json"), "w") as fh:   # actor-gatherer's dashboard's
            json.dump({"url": "http://127.0.0.1:4200", "pid": os.getpid()}, fh)
        with unittest.mock.patch.dict(os.environ, {"AG_HOME": self.home}):
            os.environ.pop("AG_DASHBOARD", None)
            self.assertIsNone(actors.dashboard_url())
            self.assertIsNone(agapps.dashboard())
            self.assertEqual(merge.busy(), [f"the dashboard (pid {os.getpid()})"])   # but merging sees every dashboard
            self.assertEqual(galaxia_home.write_address("http://127.0.0.1:54111/"), self.own("address.json"))
            self.assertEqual(actors.dashboard_url(), "http://127.0.0.1:54111")
            self.assertEqual(agapps.dashboard(), "http://127.0.0.1:54111")
            self.assertEqual(merge.busy(), [f"the dashboard (pid {os.getpid()})"])
            os.environ["AG_DASHBOARD"] = "http://127.0.0.1:54112/"               # the one that runs the agent: first
            self.assertEqual(actors.dashboard_url(), "http://127.0.0.1:54112")
            self.assertEqual(agapps.dashboard(), "http://127.0.0.1:54112")


if __name__ == "__main__":
    unittest.main()
