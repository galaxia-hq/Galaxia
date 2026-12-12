"""Step 38's guard (DESIGN.md, step 38): nothing opens one of the home's databases -- log.db, agents/context.db,
agents/agents.db, galaxia.db -- but the database service (galaxia/core/db/server.py, served by the log service's process)
and its clients (galaxia/core/db/client.py, galaxia/platform/src/connections/services/db_client.ts).

Phase by phase, the code that opens them itself switches to the clients. TO_SWITCH lists what is left, each file with how
many opens it has and the phase that switches it: a file not listed that opens a database, or a listed one with more
opens than it says, fails here -- so no new direct open comes in while the phases go on. A phase that switches a file
takes it off the list; phase 5 leaves the list empty, and this test then holds the rule whole.

What it looks for: Python's `sqlite3.connect(`, node:sqlite's `new DatabaseSync(`, and SQL's `ATTACH DATABASE`, in
Galaxia's own code (galaxia/, but the SDK apps are written with: an app's data is its own). Not looked at: code that
only asks whether a database file exists (the desktop app's servers.ts, the machines' probe, `galaxia client`), which
opens nothing."""

import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import _suite_home  # noqa: E402,F401 - the suite's home, never the user's

OPENS = re.compile(r"sqlite3\.connect\(|new DatabaseSync\(|ATTACH\s+DATABASE", re.I)

#: Not Galaxia's databases opened behind the service's back: the service itself, and another program's own database.
ALLOWED = {
    "galaxia/agents/execution/runtime/session_sync.py": "the instance-owned pending session queue outside the replica",
    "galaxia/core/db/server.py": "the database service: the one process that opens the home's databases",
    "galaxia/core/log/service.py": "the log's writer, in the database service's own process",
    "galaxia/core/db/changes.py": "the service's copies (step 45): a snapshot made on the service's own connection",
    "galaxia/core/db/copy.py": "an instance's copies of a server's databases (step 45, R3): their one writer, and the "
                               "database service of that folder",
    "galaxia/agents/execution/harnesses/agy/record.py": "Antigravity's own database, not Galaxia's",
}

#: The direct opens still to switch to the clients: file -> (its opens, the phase that switches it).
TO_SWITCH = {
    "galaxia/agents/context/ops.py": (1, 5),                    # log.db's readers (5)
    "galaxia/core/log/query.py": (2, 5),                        # and what opens through its `connect`: agents/db.py's
                                                                # group_db and kept_group_db (step 39c: kept open)
    "galaxia/core/log/writes.py": (2, 5),
    "galaxia/agents/knowledge/feed.py": (1, 5),
    "galaxia/agents/knowledge/agents/placement.py": (1, 5),
    "galaxia/agents/knowledge/history/watched.py": (1, 5),
    "galaxia/agents/organization/members.py": (2, 5),
    "galaxia/agents/execution/harnesses/launching.py": (1, 5),
    "galaxia/cli/config.py": (1, 5),
    "galaxia/testing/home.py": (1, 5),                          # the test harness's homes
}

SKIP_DIRS = {"node_modules", "dist", "__pycache__", ".venv", "sdk"}


def opens_by_file():
    found = {}
    top = os.path.join(ROOT, "galaxia")
    for folder, dirs, files in os.walk(top):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        rel_folder = os.path.relpath(folder, ROOT)
        if rel_folder.split(os.sep)[:3] == ["galaxia", "platform", "test"]:
            continue
        for name in files:
            if not name.endswith((".py", ".ts", ".mjs")) or name.endswith((".test.ts", ".gen.ts")):
                continue
            path = os.path.join(folder, name)
            with open(path, encoding="utf-8", errors="replace") as fh:
                n = len(OPENS.findall(fh.read()))
            if n:
                found[os.path.relpath(path, ROOT).replace(os.sep, "/")] = n
    return found


class GuardTest(unittest.TestCase):
    def test_nothing_new_opens_a_database_behind_the_service(self):
        found = opens_by_file()
        problems = []
        for path, n in sorted(found.items()):
            if path in ALLOWED:
                continue
            listed = TO_SWITCH.get(path)
            if listed is None:
                problems.append(f"{path} opens a database itself ({n}x): read and write it through the database "
                                f"service's client (galaxia/core/db/client.py, or the platform's db_client.ts)")
            elif n > listed[0]:
                problems.append(f"{path} opens a database itself {n}x, {n - listed[0]} more than before step 38's "
                                f"phase {listed[1]} switches it: open it through the service's client")
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_the_list_says_what_is_left(self):
        found = opens_by_file()
        stale = [f"{path}: listed with {n} open(s), has {found.get(path, 0)} -- take it off TO_SWITCH (or lower it)"
                 for path, (n, _) in TO_SWITCH.items() if found.get(path, 0) < n]
        self.assertEqual(stale, [], "\n" + "\n".join(stale))
        missing = [p for p in ALLOWED if p not in found]
        self.assertEqual(missing, [], "ALLOWED names a file that opens no database now")


if __name__ == "__main__":
    unittest.main()
