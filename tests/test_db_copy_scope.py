"""Every table of a home's databases has a rule saying what a copy by group keeps of it (galaxia/core/db/scope.py;
DESIGN.md step 45, R2): a table with none is sent empty -- safe, but what an instance on another machine reads of it
is then nothing, so a table added without a rule fails here first. The home's databases as a platform, its agent
service and its log service make them, and the context side's as its schema does."""

import os
import sqlite3
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import _suite_home  # noqa: E402,F401 - the suite's home, never the user's, before anything reads one
from galaxia.agents.context.store import schema as context_schema  # noqa: E402
from galaxia.core import home as homes  # noqa: E402
from galaxia.core.db import changes as C  # noqa: E402
from galaxia.core.db import scope  # noqa: E402
from galaxia.testing.home import HomeBase  # noqa: E402
from galaxia.testing.platform import Platform  # noqa: E402


class EveryTableHasARule(HomeBase):
    def test_every_table_of_a_started_home(self):
        d = Platform().within(self)
        home = self.home if hasattr(self, "home") else os.environ["GALAXIA_HOME"]
        context = homes.context_db(home)
        os.makedirs(os.path.dirname(context), exist_ok=True)
        c = sqlite3.connect(context, isolation_level=None)
        try:
            context_schema.create(c)
        finally:
            c.close()
        missing = {}
        for path in (homes.log_db(home), os.path.join(homes.data(home), "galaxia.db"), homes.agents_db(home), context):
            if not os.path.exists(path):
                missing[os.path.basename(path)] = ["(no database made)"]
                continue
            c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            try:
                names = [n for n, _ in C.tables(c)]
            finally:
                c.close()
            rules = scope.keep(path)
            lacking = sorted(n for n in names if n not in rules)
            if lacking:
                missing[os.path.basename(path)] = lacking
        self.assertEqual(missing, {}, "tables with no rule in galaxia/core/db/scope.py's RULES (a copy by group "
                                      "sends them empty): say what of each a copy keeps")


if __name__ == "__main__":
    unittest.main()
