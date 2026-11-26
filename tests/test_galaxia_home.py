"""Galaxia's data its own (DESIGN.md, "The end", step 13): what the application keeps is in <home>/galaxia/
(application_layer/server/galaxia_home.py) -- its database (store.py), its files -- and what the agent layer keeps in
its own folder there, <home>/galaxia/agent_layer/ (home_kit/own.py) -- its database (home_kit/store.py), the home's
instructions for a coordinator, its sessions' logs -- and the desktop app's profile in <home>/galaxia/desktop/
(frontend/desktop/src/profile.ts, tested there), apart from actor-gatherer's dashboard, which may share the home. The
first time each runs on a home laid out as before, it copies in what it kept in the dashboard's places, once, and never
changes them: actor-gatherer's files are byte for byte as they were after Galaxia's first run and use."""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_layer.api import where  # noqa: E402
from application_layer.server import (app_ports, app_schedules, app_settings, avatars, desktop,  # noqa: E402
                                      galaxia_home, hiding, saved, seen, store, tasks, titles)
from application_layer.server.application_side import ApplicationSide  # noqa: E402
from agent_layer.api.application import AgentsMoved, GroupMerged  # noqa: E402
from agent_layer.api import local  # noqa: E402
from agent_layer.coordination import coordination, folders, gatherer_folders  # noqa: E402
from agent_layer.runtime import merges, sessions  # noqa: E402
from agent_layer.api import wire  # noqa: E402
from home_kit import own, store as agent_store  # noqa: E402
from test_daemon import PYTHON, DaemonBase  # noqa: E402

#: The dashboard's own database as actor-gatherer keeps it: the application's tables of before, among the agent
#: layer's -- `sessions` before a column added since (`harness_id`), `folders` before `closed`, its sequence past a
#: folder deleted; `runtime_facts_kept`, Galaxia's own -- and a table of agent branches no one keeps now; `saved` with
#: the column it had once, `avatars` without the one it has now.
OLD_TABLES = """
CREATE TABLE sessions (session_id TEXT PRIMARY KEY, gatherer TEXT NOT NULL, harness TEXT NOT NULL, cwd TEXT NOT NULL,
                       permission_mode TEXT NOT NULL, created_at TEXT NOT NULL, turns INTEGER NOT NULL DEFAULT 0,
                       status TEXT NOT NULL, last_error TEXT, kept REAL NOT NULL DEFAULT 0, model TEXT, started_as TEXT,
                       ended REAL NOT NULL DEFAULT 0, role TEXT, over TEXT);
CREATE TABLE folders (id INTEGER PRIMARY KEY AUTOINCREMENT, gatherer TEXT NOT NULL, parent INTEGER, name TEXT NOT NULL,
                      at TEXT NOT NULL);
CREATE UNIQUE INDEX folders_named ON folders (gatherer, ifnull(parent, 0), name COLLATE NOCASE);
CREATE TABLE filed (gatherer TEXT NOT NULL, channel TEXT NOT NULL, folder INTEGER NOT NULL, at TEXT NOT NULL,
                    PRIMARY KEY (gatherer, channel));
CREATE TABLE merged_groups (gatherer TEXT PRIMARY KEY, into_group TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE runtime_facts_kept (at REAL NOT NULL);
INSERT INTO sessions (session_id, gatherer, harness, cwd, permission_mode, created_at, status)
    VALUES ('c1', 'g', 'claude', '/', 'auto', 'then', 'stopped');
INSERT INTO folders (id, gatherer, parent, name, at) VALUES (4, 'g', NULL, 'Plots', 'then'), (5, 'g', NULL, 'Gone', 'then');
DELETE FROM folders WHERE id = 5;
INSERT INTO filed VALUES ('g', 'c1', 4, 'then');
INSERT INTO merged_groups VALUES ('old', 'g', 'then');
INSERT INTO runtime_facts_kept VALUES (1.0);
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
    "gatherer_agent.md": b"Coordinate {gatherer}, as the reader asks.",
}
#: The rest of the home as actor-gatherer's dashboard and desktop app keep it, by its path in the home: its sessions'
#: logs (and its own restart's, and that of a session it no longer has), the desktop app's profile.
OLD_HOME_FILES = {
    os.path.join("logs", "dashboard", "c1.log"): b"ag: the agent exited (1)\n",
    os.path.join("logs", "dashboard", "restart.log"): b"restarted\n",
    os.path.join("logs", "dashboard", "gone.log"): b"a session no longer kept\n",
    os.path.join("desktop", "window.json"): b'{"width": 900, "height": 700}',
    os.path.join("desktop", "Partitions", "browser-x", "Cookies"): b"a Browser's logins",
}
#: What the agent layer's first run copies of it (home_kit/own.py).
AGENT_COPIED = [f"dashboard.db: {t}" for t in ("filed", "folders", "merged_groups", "runtime_facts_kept", "sessions")] \
    + ["dashboard/gatherer_agent.md", "logs/dashboard/: 1 sessions' logs"]


def lay_out_as_before(home: str) -> None:
    """`home` as actor-gatherer's dashboard keeps it (OLD_TABLES, OLD_FILES, OLD_HOME_FILES)."""
    os.makedirs(os.path.join(home, "dashboard"), exist_ok=True)
    conn = sqlite3.connect(os.path.join(home, "dashboard.db"))
    conn.executescript(OLD_TABLES)
    conn.commit()
    conn.close()
    files = {**{os.path.join("dashboard", name): data for name, data in OLD_FILES.items()}, **OLD_HOME_FILES}
    for name, data in files.items():
        path = os.path.join(home, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)


def actor_gatherers(home: str) -> dict:
    """Every file of actor-gatherer's dashboard and desktop app in `home` -- dashboard.db (and its journal files, if
    any), everything under dashboard/, logs/dashboard/ and desktop/ -- by its path: the hash of its bytes."""
    found = {}
    for name in os.listdir(home):
        if name.startswith("dashboard.db"):
            found[name] = None
    for top in ("dashboard", os.path.join("logs", "dashboard"), "desktop"):
        for folder, _, names in os.walk(os.path.join(home, top)):
            for name in names:
                found[os.path.relpath(os.path.join(folder, name), home)] = None
    for rel in found:
        with open(os.path.join(home, rel), "rb") as fh:
            found[rel] = hashlib.sha256(fh.read()).hexdigest()
    return found


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class HomeTest(unittest.TestCase):
    """A home of the test's own, the agent layer (and so the application) pointed at it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "ag")
        self.was = where.point_at(self.home)
        self.addCleanup(where.point_at, self.was)
        self.addCleanup(self.tmp.cleanup)

    def again(self):
        """As a process that starts anew: what this one knows of the copies forgotten (the marks on disk are not)."""
        galaxia_home._copied.discard(self.home)
        own._copied.discard(self.home)

    def own(self, *parts):
        return os.path.join(self.home, "galaxia", *parts)

    def agents(self, *parts):
        """In the agent layer's own folder of the home."""
        return os.path.join(self.home, "galaxia", "agent_layer", *parts)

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
        self.assertEqual(os.listdir(self.own("extracts")), ["0123456789ab.json"])  # (Chat's backend copies them on)
        self.assertEqual(os.listdir(self.own("views")), ["mine.js"])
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
        """A dashboard serving the home, its pages' writes made by their routes, its agent layer's copied as it is
        built and read since: no file of actor-gatherer's changes, dashboard.db neither."""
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
            with urllib.request.urlopen(url + "/api/sessions", timeout=30) as answer:
                self.assertEqual([s["session_id"] for s in json.load(answer)], ["c1"])     # the agent layer's copy
        finally:
            httpd.shutdown()
            httpd.server_close()
        self.assertEqual(titles.stored(), {"g": "From Galaxia"})
        self.assertIn("dashboard.db: titles", self.mark()["copied"])            # copied as it started
        with open(self.agents("copied.json"), encoding="utf-8") as fh:
            self.assertEqual(sorted(json.load(fh)["copied"]), sorted(AGENT_COPIED))     # and the agent layer's
        self.assertEqual(actor_gatherers(self.home), before)
        self.assertEqual(self.applications_rows(), rows_before)

    def applications_rows(self) -> dict:
        """The application's tables of before in actor-gatherer's dashboard.db: {table: its rows}."""
        conn = sqlite3.connect(f"file:{os.path.join(self.home, 'dashboard.db')}?mode=ro", uri=True)
        try:
            return {t: sorted(conn.execute(f"SELECT * FROM {t}").fetchall())
                    for t in ("saved", "seen", "avatars", "tasks", "tasked", "tasks_grouped", "hiding", "titles")}
        finally:
            conn.close()


class AgentLayerCopiedTest(HomeTest):
    """The agent layer's own, apart from actor-gatherer's dashboard: what it kept in the dashboard's places copied into
    its own folder, <home>/galaxia/agent_layer/, once (home_kit/own.py), by its own code, as its side is built."""

    def tables(self) -> set:
        conn = sqlite3.connect(f"file:{self.agents('agent.db')}?mode=ro", uri=True)
        try:
            return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        finally:
            conn.close()

    def agents_mark(self) -> dict:
        with open(self.agents("copied.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def test_a_home_laid_out_as_before_has_the_agent_layer_s_copied_into_its_own_folder_once(self):
        lay_out_as_before(self.home)
        self.assertEqual(sessions.stored(), [])                                 # a read copies nothing
        self.assertFalse(os.path.exists(self.agents()))
        copied = own.copy_once()                                                # as its side is built
        self.assertEqual(sorted(copied), sorted(AGENT_COPIED))
        self.assertEqual(self.agents_mark()["copied"], copied)
        self.assertEqual(agent_store.path(), self.agents("agent.db"))
        self.assertEqual(self.tables(), {"sessions", "folders", "filed", "merged_groups", "runtime_facts_kept",
                                         "sqlite_sequence"})   # not the application's, nor actor-gatherer's own
        row = sessions.stored()[0]
        self.assertEqual((row["session_id"], row["gatherer"], row["harness_id"]), ("c1", "g", None))
        self.assertEqual(folders.stored(), {"g": {"folders": [{"id": 4, "parent": None, "name": "Plots", "closed": None}],
                                                  "filed": {"c1": 4}}})
        self.assertEqual(merges.stored(), {"old": "g"})
        self.assertEqual(folders.make("g", "Next"), 6 + folders.APART)          # its ids go on after the last one made,
        #                                                                         apart from actor-gatherer's
        agent_store.write("sessions").close()
        with agent_store.reading() as conn:                                     # columns added since: at its first
            self.assertIn("closed", agent_store.columns(conn, "folders"))      # write, as they would have been there
            self.assertIn("harness_id", agent_store.columns(conn, "sessions"))
        self.assertEqual(coordination.instructions("g"), "Coordinate g, as the reader asks.")
        self.assertEqual(sessions._why("c1"), "the agent exited (1)")          # its log, copied
        self.assertEqual(os.listdir(self.agents("logs")), ["c1.log"])          # its sessions' logs alone

        # actor-gatherer's dashboard goes on with its own: what it keeps after is never copied in again
        conn = sqlite3.connect(os.path.join(self.home, "dashboard.db"))
        conn.execute("INSERT INTO sessions (session_id, gatherer, harness, cwd, permission_mode, created_at, status) "
                     "VALUES ('c2', 'g', 'claude', '/', 'auto', 'now', 'stopped')")
        conn.commit()
        conn.close()
        os.remove(self.agents("gatherer_agent.md"))
        self.again()
        self.assertEqual(own.copy_once(), [])
        self.assertEqual([s["session_id"] for s in sessions.stored()], ["c1"])
        self.assertFalse(os.path.exists(self.agents("gatherer_agent.md")))

    def test_a_home_with_nothing_from_before_is_marked_and_nothing_is_made(self):
        os.makedirs(self.home)
        self.assertEqual(own.copy_once(), [])
        self.assertEqual(self.agents_mark()["copied"], [])
        self.assertEqual(set(os.listdir(self.agents())) - {".copying"}, {"copied.json"})   # (and the copy's lock)
        self.assertEqual(sessions.stored(), [])

    def test_a_home_with_none_of_the_agent_layer_s_tables_has_no_database_made(self):
        os.makedirs(self.home)
        conn = sqlite3.connect(os.path.join(self.home, "dashboard.db"))
        conn.execute("CREATE TABLE titles (gatherer TEXT PRIMARY KEY, title TEXT NOT NULL, at TEXT NOT NULL)")
        conn.commit()
        conn.close()
        self.assertEqual(own.copy_once(), [])
        self.assertFalse(os.path.exists(self.agents("agent.db")))

    def test_no_home_no_copy_and_no_mark_till_there_is_one(self):
        self.assertEqual(own.copy_once(), [])
        self.assertFalse(os.path.exists(self.home))
        lay_out_as_before(self.home)                                             # (made since, by actor-gatherer)
        self.assertIn("dashboard.db: sessions", own.copy_once())

    def test_a_copy_that_fails_is_said_and_tried_again_by_the_next_process(self):
        lay_out_as_before(self.home)
        with unittest.mock.patch.object(agent_store, "copy_in", side_effect=sqlite3.OperationalError("database is locked")), \
                unittest.mock.patch("sys.stderr") as said:
            self.assertEqual(own.copy_once(self.home), [])
        self.assertIn("database is locked", "".join(c.args[0] for c in said.write.call_args_list))
        self.assertFalse(os.path.exists(self.agents("copied.json")))
        self.assertEqual(own.copy_once(), [])                                   # (not again in this process)
        self.again()
        self.assertEqual(sorted(own.copy_once()), sorted(AGENT_COPIED))

    def test_two_threads_copy_it_once(self):
        lay_out_as_before(self.home)
        got, threads = [], [threading.Thread(target=lambda: got.append(own.copy_once(self.home))) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(len(g) > 0 for g in got), [False, False, False, True])

    def test_processes_starting_at_once_copy_it_once(self):
        """As a dashboard and the home's daemon starting at once, each its agent layer's: the lock held across
        processes, the second finding the first's mark."""
        lay_out_as_before(self.home)
        code = "import json, sys; from home_kit import own; print(json.dumps(own.copy_once(sys.argv[1])))"
        env = {**os.environ, "PYTHONPATH": os.pathsep.join([ROOT, os.environ.get("PYTHONPATH", "")])}
        runs = [subprocess.Popen([sys.executable, "-c", code, self.home], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 text=True, env=env) for _ in range(4)]
        got = []
        for run in runs:
            out, err = run.communicate(timeout=60)
            self.assertEqual(run.returncode, 0, err)
            got.append(json.loads(out))
        self.assertEqual(sorted(len(g) for g in got), [0, 0, 0, len(AGENT_COPIED)])
        self.assertEqual(sorted(self.agents_mark()["copied"]), sorted(AGENT_COPIED))
        self.assertEqual([n for n in os.listdir(self.agents()) if n.endswith(".tmp")], [])      # nothing left aside

    def test_the_agent_side_copies_as_it_is_built_and_alone_only_as_it_starts(self):
        lay_out_as_before(self.home)
        local.alone()                                                            # a read: nothing copied
        self.assertFalse(os.path.exists(self.agents()))
        api = local.build(False)                                                 # its side, as a dashboard builds it
        self.addCleanup(api.shutdown)
        self.assertEqual([s["session_id"] for s in api.sessions()], ["c1"])
        self.assertEqual(sorted(self.agents_mark()["copied"]), sorted(AGENT_COPIED))
        other = os.path.join(self.tmp.name, "other")
        lay_out_as_before(other)
        where.point_at(other)
        local.alone(starting=True)                                               # `ag dashboard --out`
        self.assertTrue(os.path.exists(os.path.join(other, "galaxia", "agent_layer", "copied.json")))

    def test_the_folders_an_older_layout_kept_of_saved_actors_are_made_in_the_copy(self):
        """A dashboard.db from before folders.py (its `saved_folders`, `saved.folder`): its folders made in the copy as
        folders.py makes them from those, which the copy then leaves out (the application's, and gone)."""
        os.makedirs(self.home)
        conn = sqlite3.connect(os.path.join(self.home, "dashboard.db"))
        conn.executescript("""
            CREATE TABLE sessions (session_id TEXT PRIMARY KEY, gatherer TEXT NOT NULL, harness TEXT NOT NULL,
                                   cwd TEXT NOT NULL, permission_mode TEXT NOT NULL, created_at TEXT NOT NULL,
                                   turns INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL, last_error TEXT);
            CREATE TABLE saved_folders (gatherer TEXT NOT NULL, name TEXT NOT NULL, at TEXT NOT NULL);
            CREATE TABLE saved (gatherer TEXT NOT NULL, channel TEXT NOT NULL, at TEXT NOT NULL, folder TEXT,
                                PRIMARY KEY (gatherer, channel));
            INSERT INTO saved_folders VALUES ('g', 'Reading', 'then');
            INSERT INTO saved VALUES ('g', 'c1', 'then', 'Reading');""")
        conn.commit()
        conn.close()
        before = actor_gatherers(self.home)
        self.assertEqual(sorted(own.copy_once()), ["dashboard.db: filed", "dashboard.db: folders",
                                                   "dashboard.db: sessions"])
        self.assertEqual(folders.stored(), {"g": {"folders": [{"id": 1, "parent": None, "name": "Reading", "closed": None}],
                                                  "filed": {"c1": 1}}})
        self.assertEqual(self.tables(), {"sessions", "folders", "filed", "sqlite_sequence"})
        self.assertEqual(actor_gatherers(self.home), before)


class AgentLayerUntouchedTest(HomeTest):
    """Actor-gatherer's files, byte for byte as they were, after the agent layer's first run and use: its sessions
    made, messaged (their logs written), discarded; folders and folders of groups made, renamed, filed; groups merged."""

    def test_the_agent_layer_s_first_run_and_use_leave_actor_gatherer_s_files_as_they_were(self):
        from test_dashboard_sessions import FAKE_AG
        lay_out_as_before(self.home)
        before = actor_gatherers(self.home)
        work = os.path.join(self.tmp.name, "work")
        os.makedirs(work)
        fake = os.path.join(self.tmp.name, "fake_ag.py")
        with open(fake, "w") as fh:
            fh.write(FAKE_AG)
        with open(os.path.join(self.home, "config.toml"), "w") as fh:          # (ag's, which both share)
            fh.write('[dashboard]\nchat = "headless"\n')
        env = unittest.mock.patch.dict(os.environ, {"AG_COMMAND": f"{sys.executable} {fake}",
                                                    "FAKE_AG_LOG": os.path.join(self.tmp.name, "fake.log"),
                                                    "FAKE_AG_DELAY": "0",
                                                    "CLAUDE_CONFIG_DIR": os.path.join(self.tmp.name, "claude")})
        env.start()
        self.addCleanup(env.stop)
        self.assertTrue(own.copy_once())                                        # its first run
        started = sessions.Sessions()
        self.addCleanup(started.close)
        sid = started.create("g", work)["session_id"]
        started.send(sid, "hello")
        end = time.time() + 30
        while next(x for x in started.list() if x["session_id"] == sid)["turns"] < 1:
            self.assertLess(time.time(), end, "its first turn")
            time.sleep(0.05)
        started.stop(sid)
        started._set("c1", status="idle")
        started.discard(started.create("g", work)["session_id"])
        fid = folders.make("g", "Figures")
        folders.rename("g", fid, "Plots now")
        folders.file("g", ["c1", sid], fid)
        gid = gatherer_folders.make("Papers")
        gatherer_folders.file(["g"], gid)
        with agent_store.transaction("merged_groups") as conn:
            merges.add(conn, "h", "g")
        started.close()
        self.assertTrue(os.path.exists(sessions.log_path(sid)))
        self.assertEqual(os.path.dirname(sessions.log_path(sid)), self.agents("logs"))
        self.assertEqual(actor_gatherers(self.home), before)
        self.assertEqual(os.listdir(os.path.join(self.home, "logs", "dashboard")).count(f"{sid}.log"), 0)


class DaemonCopyTest(DaemonBase):
    """With the agent layer in the home's daemon: the daemon and another agent layer (a dashboard's own, in-process)
    starting at once copy it once; a dashboard reaching the daemon finds its agents there, and its use of them -- an
    agent started and messaged in the daemon -- leaves actor-gatherer's files as they were."""

    def test_the_daemon_and_another_agent_layer_starting_at_once_copy_it_once_and_leave_actor_gatherer_s_as_it_was(self):
        lay_out_as_before(self.home)
        before = actor_gatherers(self.home)
        self.addCleanup(where.point_at, where.point_at(self.home))
        daemon = subprocess.Popen([PYTHON, "-m", "agent_layer.daemon", "--home", self.home, "--no-live-updates"],
                                  env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL)
        self.dashboards.append(daemon)                  # (ended with the test)
        with unittest.mock.patch.dict(os.environ, {"AG_HOME": self.home, "AG_COMMAND": self.env["AG_COMMAND"]}):
            api = local.build(False)                    # meanwhile, in this process
        self.addCleanup(api.shutdown)
        self.assertEqual([s["session_id"] for s in api.sessions()], ["c1"])
        self.until(lambda: wire.running(self.home), what="the daemon")
        proc, url = self.dashboard()                    # socket mode: the daemon's agents
        self.assertEqual(wire.running(self.home), daemon.pid)
        self.assertEqual([s["session_id"] for s in self.get(url, "/api/sessions")], ["c1"])
        code, made = self.post(url, "/api/sessions", {"gatherer": "g", "cwd": self.work})
        self.assertEqual(code, 200, made)
        agent = made["session_id"]
        code, sent = self.post(url, "/api/send", {"session_id": agent, "text": "hello"})
        self.assertEqual(code, 200, sent)
        row = lambda: next(s for s in self.get(url, "/api/sessions") if s["session_id"] == agent)   # noqa: E731
        self.until(lambda: row()["turns"] == 1, what="its first turn")
        with open(os.path.join(self.home, "galaxia", "agent_layer", "copied.json"), encoding="utf-8") as fh:
            self.assertEqual(sorted(json.load(fh)["copied"]), sorted(AGENT_COPIED))
        self.assertTrue(os.path.exists(os.path.join(self.home, "galaxia", "agent_layer", "logs", f"{agent}.log")))
        self.assertNotIn("not copied", self.daemon_log())
        proc.terminate()
        proc.wait(30)
        self.assertEqual(wire.stop(self.home), daemon.pid)
        self.assertNotIn("not copied", "".join(proc.said))
        self.assertEqual(actor_gatherers(self.home), before)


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
