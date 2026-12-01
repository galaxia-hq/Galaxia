"""The application's own database (application_layer/server/store.py, <home>/galaxia.db): every table declared
once, made at its first write, its schema's version kept and stepped up; what each does when an actor moves group, a
group is merged or an actor is discarded, as the agent layer tells it (application_side.py); and a locked database never
read as nothing kept."""
import os
import re
import sqlite3
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from galaxia.agents.api import where  # noqa: E402
from application_layer.server import avatars, hiding, saved, seen, store, tasks, titles  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER = os.path.join(ROOT, "application_layer", "server")


class StoreBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.was = where.point_at(self.tmp.name)

    def tearDown(self):
        where.point_at(self.was)
        self.tmp.cleanup()

    def rows(self, table, *columns):
        with store.reading() as conn:
            return sorted(conn.execute(f"SELECT {', '.join(columns or ('group_name',))} FROM {table}"))


#: the one module that makes tables in a database not the application's own: the list's folders' adapter (step 19b,
#: phase 4), its tables in the agent layer's database where they were until step 21 moves them here
KEPT_ELSEWHERE = os.path.join(SERVER, "folders", "kept.py")


class DeclaredTest(StoreBase):
    def test_every_table_the_application_makes_is_declared_by_a_module_the_store_loads(self):
        """(But the list's folders, kept where they were until step 21 -- the agent layer's database -- by the one
        adapter, folders/kept.py: KEPT_ELSEWHERE.)"""
        made, owners = set(), set()
        for folder, dirs, names in os.walk(SERVER):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "static", "vendor")]
            for name in names:
                path = os.path.join(folder, name)
                if name.endswith(".py") and path not in (os.path.join(SERVER, "store.py"), KEPT_ELSEWHERE):
                    with open(path, encoding="utf-8") as fh:
                        found = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", fh.read())
                    made |= set(found)
                    if found:
                        owners.add(os.path.relpath(path, SERVER)[:-3].replace(os.sep, "."))
        self.assertEqual(owners, set(store.MODULES))
        self.assertEqual(made, {t.name for t in store._declared()})

    def test_a_table_naming_a_group_says_what_a_merge_does_to_it(self):
        with self.assertRaisesRegex(ValueError, "names a group"):
            store.table("t_unsaid", "CREATE TABLE IF NOT EXISTS t_unsaid (group_name TEXT NOT NULL, x TEXT)")
        self.assertNotIn("t_unsaid", store.TABLES)


class MadeTest(StoreBase):
    def test_nothing_is_made_by_a_read(self):
        self.assertEqual((saved.stored(), seen.stored(), hiding.stored(), tasks.stored()), ({}, None, {}, {}))
        self.assertFalse(os.path.exists(store.path()))
        saved.choose("g", "c1", True)
        self.assertEqual(store.path(), os.path.join(self.tmp.name, "galaxia.db"))     # at the top of Galaxia's home
        self.assertEqual(seen.stored(), None)             # its table not made yet: "never kept", not "nothing seen"
        self.assertEqual(saved.stored(), {"g": {"c1": saved.stored()["g"]["c1"]}})

    def test_a_table_dropped_since_is_made_again(self):
        store.write("titles").close()
        conn = sqlite3.connect(store.path())
        conn.execute("DROP TABLE titles")
        conn.commit()
        conn.close()
        titles.give("g", "Group G")
        self.assertEqual(titles.stored(), {"g": "Group G"})

    def test_the_schema_s_version_is_kept_and_a_file_of_an_older_one_stepped_up(self):
        titles.give("g", "Group G")
        with store.reading() as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], store.SCHEMA_VERSION)
        conn = sqlite3.connect(store.path())
        conn.execute("PRAGMA user_version = 0")           # as a file of before the step below
        conn.commit()
        conn.close()
        step = store.SCHEMA_VERSION + 1

        def renamed_where(c):                             # a step: titles given a column
            if store.has(c, "titles"):
                c.execute("ALTER TABLE titles ADD COLUMN by TEXT")
        with unittest.mock.patch.object(store, "SCHEMA_VERSION", step), \
                unittest.mock.patch.dict(store.MIGRATIONS, {step: renamed_where}):
            store.write("saved").close()
            store.write("saved").close()                  # once
            with store.reading() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], step)
                self.assertIn("by", store.columns(conn, "titles"))
                self.assertTrue(store.has(conn, "saved"))
        self.assertEqual(titles.stored(), {"g": "Group G"})


class FollowTest(StoreBase):
    def test_an_actor_that_moves_takes_every_row_kept_of_it_and_its_task(self):
        for c in ("c1", "c2"):
            saved.choose("a", c, True)
            seen.look([["a", c, 1.0]])
        tasks.add("a", "c1", ["app:notes"])               # c1's task, with an app
        with store.transaction() as conn:
            store.move_actors(conn, "a", "b", ["c1", "app:notes"])
        for table in ("saved", "seen"):
            with self.subTest(table=table):
                self.assertEqual(self.rows(table, "group_name", "channel"), [("a", "c2"), ("b", "c1")])
        self.assertEqual(self.rows("tasked", "group_name", "channel"), [("b", "app:notes"), ("b", "c1")])   # c2: in none
        self.assertEqual(self.rows("tasks", "group_name"), [("b",)])

    def test_a_group_merged_into_another_is_followed_as_each_table_says(self):
        saved.choose("a", "c1", True)
        hiding.choose("a", "hidden")
        titles.give("a", "Group A")
        titles.give("b", "Group B")
        with store.transaction("tasks_grouped") as conn:
            conn.execute("INSERT INTO tasks_grouped (group_name, at) VALUES ('a', 'then')")
        with store.transaction() as conn:
            store.merge_group(conn, "a", "b")
        self.assertEqual(self.rows("saved"), [("b",)])                               # an actor's rows: the group's now
        self.assertEqual((hiding.stored(), titles.stored()), ({}, {"b": "Group B"}))  # its own choices: gone with it
        self.assertEqual(self.rows("tasks_grouped"), [])

    def test_a_discarded_actor_s_rows_go(self):
        saved.choose("a", "c1", True)
        seen.look([["a", "c1", 1.0]])
        tasks.add("a", "c1", ["c2"])
        with store.transaction() as conn:
            store.discard_actor(conn, "a", "c1")
        self.assertEqual((self.rows("saved"), self.rows("seen"), self.rows("tasked"), self.rows("tasks")),
                         ([], [], [], []))                # its task: one item left, so gone (tasks.py's tidy)


class LockedTest(StoreBase):
    def test_a_locked_database_is_an_error_not_nothing_kept(self):
        saved.choose("g", "c1", True)
        hold = sqlite3.connect(store.path(), isolation_level=None)
        hold.execute("BEGIN EXCLUSIVE")
        self.addCleanup(hold.close)
        with unittest.mock.patch.object(store, "TIMEOUT", 0.1):
            for read in (saved.stored, hiding.stored, titles.stored, tasks.stored, avatars.kept):
                with self.subTest(read=read.__module__):
                    with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                        read()
        hold.execute("ROLLBACK")
        self.assertEqual(list(saved.stored()["g"]), ["c1"])


if __name__ == "__main__":
    unittest.main()
