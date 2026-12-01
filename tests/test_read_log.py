"""The read log as the platform sums it (galaxia/agents/view/reads.py's `sent_by_read`): each read's tokens from the stays
are its items added up, and they are the same before and after a gatherer's file is moved to stays. ag's own tests of
the read log and its move are ag's own suite's (tests/context/test_read_log.py)."""
import os
import random
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from galaxia.agents.context.store import migrate, paths, schema  # noqa: E402
from galaxia.agents.context.store import operations as store  # noqa: E402
from galaxia.agents.context.interface import Ref  # noqa: E402


class Count:
    def count(self, text):
        return len(text)


TOK = Count()
A, B = {"channel": "a", "cwd": "/w"}, {"channel": "b", "cwd": "/w"}

# What an older ag ran to log a read: its row, then one row per item, in order (operations.record_read before stays).
OLD_READ = ("INSERT INTO _reads (read_at, row_id, manager, p_channel, p_cwd) VALUES ('2026-10-01T00:00:00+00:00', 1, 'old', ?, ?)")
OLD_ITEM = "INSERT INTO _read_items (read_id, position, row_id, made_id) VALUES (?, ?, ?, ?)"


def refs(items):
    return [Ref(row_id=v) if k == "r" else Ref(made_id=v) for k, v in items]


def pairs(items):
    return [(v, None) if k == "r" else (None, v) for k, v in items]


class Base(unittest.TestCase):
    MOVED = True                                         # the read log kept as stays (migrate.py has moved it)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = paths.TRACE_DIR
        paths.TRACE_DIR = os.path.join(self.tmp.name, "gatherers")
        self.conn = schema.connect("g")
        schema.add_properties(self.conn, ["channel", "cwd"])
        if self.MOVED:
            migrate._retry(self.conn, lambda: migrate._switch(self.conn))
        room = mock.patch.object(migrate, "ROOM", 0)       # this disk's free space is no test's business
        room.start()
        self.addCleanup(room.stop)

    def tearDown(self):
        self.conn.close()
        paths.TRACE_DIR = self.saved
        self.tmp.cleanup()

    def log(self, props, items):
        return store.record_read(self.conn, props, refs(items), manager="t")

    def old_log(self, props, items, conn=None):
        conn = conn or self.conn
        with conn:
            read_id = conn.execute(OLD_READ, (props["channel"], props["cwd"])).lastrowid
            conn.executemany(OLD_ITEM, [(read_id, i, r, m) for i, (r, m) in enumerate(pairs(items))])
        return read_id

    def items(self, read_id, conn=None):
        """A read's items through the view, as an older ag (and SQL by hand) reads them."""
        return (conn or self.conn).execute("SELECT row_id, made_id FROM _read_items WHERE read_id = ? ORDER BY position",
                                           (read_id,)).fetchall()

    def check(self, logged, conn=None):
        for read_id, want in logged.items():
            self.assertEqual(self.items(read_id, conn), want, read_id)
            self.assertEqual(store.read_items(conn or self.conn, read_id), want, read_id)

    def stays(self):
        return self.conn.execute("SELECT count(*) FROM _stays").fetchone()[0]


class PlatformTest(Base):
    def test_each_read_s_sum_from_the_stays_is_its_items_added_up(self):
        from galaxia.agents.store import log as agent_log
        from galaxia.agents.view import reads as view_reads
        rng, sizes, logged, items = random.Random(5), {}, {}, []
        made = [store.make_item(self.conn, "x" * n, TOK, name="n", source=str(n)) for n in range(1, 12)]
        sizes = dict(self.conn.execute("SELECT made_id, tokens FROM _made_items"))
        for _ in range(150):
            props = rng.choice([A, {"channel": "a", "cwd": "/other"}])     # one channel, two contexts
            items = (items + [("m", rng.choice(made))]) if rng.random() < 0.7 else \
                [("m", rng.choice(made))] + items[rng.randint(0, len(items)):]
            logged[self.log(props, items)] = sum(sizes[v] for _, v in items)
        tables = agent_log.tables(self.conn)
        self.assertEqual(view_reads.sent_by_read(self.conn, "a", tables), logged)                     # the running sum
        self.assertEqual(view_reads.sent_by_read(self.conn, "a", tables - {"_stays"}), logged)   # each read's items listed
        self.assertEqual(view_reads.sent_by_read(self.conn, "b", tables), {})


class OldFile(Base):
    """A file an older ag wrote: `_read_items` one row per item, a copy of a made item for every read that sent it."""
    MOVED = False

    def setUp(self):
        super().setUp()
        self.conn.executescript("""
            DROP TRIGGER _reads_context; DROP TABLE _stays; DROP TABLE _contexts;
            DROP TABLE _made_folded; DROP INDEX _reads_context; DROP INDEX _made_items_sha;
            ALTER TABLE _reads DROP COLUMN context_id; ALTER TABLE _made_items DROP COLUMN sha;""")
        self.conn.commit()
        self.expected, self.copies = {}, {}                  # read -> [(row, made)]; copy made_id -> its text
        rng = random.Random(11)
        sections = {props["channel"]: [] for props in (A, B)}
        for i in range(60):
            props = rng.choice([A, B])
            if rng.random() < 0.15:
                sections[props["channel"]] = [rng.choice(["s1", "s2", "s3"])]          # a build: new sections
            history = sections[props["channel"]] + [f"r{j}" for j in range(i % 7 + 1)]
            items = []
            for part in history + ["notice"]:                 # each read made its items again, as copies
                if part.startswith("r"):
                    items.append(("r", int(part[1:])))
                else:
                    with self.conn:
                        made = self.conn.execute(
                            "INSERT INTO _made_items (created_at, name, source, item_json, tokens) VALUES "
                            "('2026-10-01', 'n', 's', ?, 1)", (f'"{part}"',)).lastrowid
                    self.copies[made] = part
                    items.append(("m", made))
            self.expected[self.old_log(props, items)] = pairs(items)
        self.conn.close()
        self.path = paths.db_path("g")

    def text(self, made_id, conn):
        return conn.execute("SELECT item_json FROM _made_items WHERE made_id = ?", (made_id,)).fetchone()[0]

    def same(self, conn):
        """Every read's items as they were, a made item by its text (a copy may be named by the one kept)."""
        for read_id, want in self.expected.items():
            got = self.items(read_id, conn)
            self.assertEqual([(r, None if m is None else self.text(m, conn)) for r, m in got],
                             [(r, None if m is None else f'"{self.copies[m]}"') for r, m in want], read_id)


class MoveTest(OldFile):
    def test_the_platform_s_sums_are_the_same_before_and_after_the_move(self):
        from galaxia.agents.store import log as agent_log
        from galaxia.agents.view import reads as view_reads
        self.conn = schema.connect("g")
        before = migrate._bytes(self.path)
        sums = {r: sum(1 for _, m in want if m is not None) for r, want in self.expected.items()}   # each made item 1
        for channel in ("a", "b"):                        # the platform's sums before the move ...
            mine = {r: n for r, n in sums.items() if self.conn.execute(
                "SELECT p_channel FROM _reads WHERE read_id = ?", (r,)).fetchone()[0] == channel}
            self.assertEqual(view_reads.sent_by_read(self.conn, channel, agent_log.tables(self.conn)), mine)
        result = migrate.migrate("g", vacuum=False, now=True)
        for channel in ("a", "b"):                        # ... and once it is moved
            mine = {r: n for r, n in sums.items() if self.conn.execute(
                "SELECT p_channel FROM _reads WHERE read_id = ?", (r,)).fetchone()[0] == channel}
            self.assertEqual(view_reads.sent_by_read(self.conn, channel, agent_log.tables(self.conn)), mine)
        self.same(self.conn)
        self.assertEqual(result["made_after"], len(set(self.copies.values())))
        self.assertEqual(self.conn.execute("SELECT count(*) FROM _made_items WHERE sha IS NULL").fetchone()[0], 0)
        self.assertLess(result["stays"], result["read_items"])
        self.assertEqual(self.conn.execute("SELECT count(*) FROM _made_folded").fetchone()[0],
                         len(self.copies) - len(set(self.copies.values())))
        self.assertGreater(before, 0)
        self.assertIn(migrate.DONE, {n for (n,) in self.conn.execute("SELECT name FROM _migrated")})


class ReaderTest(unittest.TestCase):
    """The platform and the agent daemon each say, as they start, that they read ag's databases (galaxia.agents.api's
    where.reading): ag's move of a database to stays does not wait for them, as it waits for an older ag."""

    def test_this_process_is_said_to_read_the_home_s_databases(self):
        from galaxia.agents.api import where
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(where.point_at, where.point_at(tmp.name))
        path = where.reading()                                  # in ag's home, the Galaxia home's ag/
        self.assertEqual(path, os.path.join(tmp.name, "ag", migrate.READERS, str(os.getpid())))
        self.assertTrue(migrate._a_reader(os.getpid(), migrate._process(os.getpid())[0], where.ag_home()))


if __name__ == "__main__":
    unittest.main()
