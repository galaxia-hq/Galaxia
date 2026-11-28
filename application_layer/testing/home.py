"""A home of a test's own: a Galaxia home -- the platform's paths pointed at a folder that is removed after, and ag's at
its ag/, as the platform lays its home out (application_layer/server/galaxia_home.py) -- with a group holding two
actors -- a Claude Code one and a Codex one, each the longest conversation of a recorded session of its harness
(fixtures/harnesses/), stored through the calls ag's hooks make, at a fixed clock -- so a test of an app has agents to
attach, message and read, as the platform's own tests have. Never the user's own: GALAXIA_HOME and AG_HOME are the
test's while it runs.

    build(home, group, actors, cwd)   that home, made at `home` (a folder that does not exist yet), ag's in its ag/ ->
                                      home
    add_group(group, actors, cwd)     another group in the home built (pointed at), its actors stored as build stores
                                      its own
    HomeBase                          unittest.TestCase: setUp makes one in a temporary folder (group "g", actors "c1",
                                      "c2"; `self.home` Galaxia's home, `self.ag_home` ag's in it), tearDown stops what
                                      serves on it -- platforms (`serving`), app hosts (`hosts`), anything
                                      (`before_home_goes`) -- before removing it
    conn(group)                       ag's database of a group, open (sqlite3), for what a test reads of its events

What builds it is ag's own code (its hooks' server calls), the same a dashboard reads; the clock held at AT while it
does, so every run stores the same times."""

import contextlib
import datetime
import io
import itertools
import json
import os
import random
import sqlite3
import tempfile
import unittest
import unittest.mock
from typing import Optional, Sequence, Tuple

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "harnesses")
AT = 1790874000                 # 2026-10-01 17:00 UTC: when the sessions were stored
NOW = AT + 3600                 # an hour after: when the browser tests run, as their page's clock and the dashboard's say
GATHERER = "demo"               # the browser tests' group
CWD = "/w/demo"
#: The executable the home's model runs ([policies.llm] claude_command, codex_command): none on any PATH, so the
#: Gatherer's calls (History's task builds, records) fail at once, as on a machine with neither CLI -- never the
#: user's own `claude` or `codex`, which would spend their subscription and answer when the network does.
NO_MODEL_CLI = "galaxia-tests-run-no-model"
#: An actor: (channel, harness, the fixture's version, its name or None, its recap or None).
Actor = Tuple[str, str, str, Optional[str], Optional[str]]
#: The browser tests' actors (serve.py; frontend/compositor/e2e's home.ts names them by what the list shows).
ACTORS: Tuple[Actor, ...] = (
    ("5f0c2a2e-8d1b-4c7e-9a3f-1b2c3d4e5f60", "claude", "2.1.314",
     "Parser fixes", "Fixed the CSV parser's quoting and added tests; a plan for streaming input waits for approval."),
    ("019a1f2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b", "codex", "0.164.0", None, None),
)
#: A Python test's actors (HomeBase): c1 on Codex, c2 on Claude Code.
TEST_ACTORS: Tuple[Actor, ...] = (("c1", "codex", "0.164.0", None, None), ("c2", "claude", "2.1.314", None, None))


def _adaptor(harness: str):
    if harness == "claude":
        from ag.integrations.harnesses.claude.adaptor.adaptor import ClaudeAdaptor
        return ClaudeAdaptor()
    from ag.integrations.harnesses.codex.adaptor.adaptor import CodexAdaptor
    return CodexAdaptor()


def _answered(history: list) -> list:
    """The history up to the probe's failing call (its last step: a request the model never answered), so each actor's
    latest turn is over and the page shows it done, not at work."""
    at = next((i for i, item in enumerate(history) if "PROBE-API-ERROR" in json.dumps(item)), len(history))
    return history[:at]


def point_at(home: str) -> None:
    """The agent layer's paths and the application's at Galaxia's home `home`, and ag's at its ag/ (each made if new):
    what every read and write of a home in this process uses."""
    from ag.ag_harness import home as ag_home
    from ag.ag_harness.store import paths
    from agent_layer.api import where
    where.point_at(home)
    os.makedirs(where.ag_home(), exist_ok=True)
    paths.AG_HOME = where.ag_home()
    paths.TRACE_DIR = os.path.join(paths.AG_HOME, "gatherers")
    ag_home._HOMES.clear()


def build(home: str, group: str = GATHERER, actors: Sequence[Actor] = ACTORS, cwd: str = CWD) -> str:
    """The home (module doc), made at `home`, the platform's paths pointed at it and ag's at its ag/."""
    from ag.ag_harness.store import paths

    os.makedirs(home)
    point_at(home)
    _store(group, actors, cwd)
    from ag.ag_harness.home import set_keys             # a model set, as `ag model` sets it: else the page opens
    cfg = os.path.join(paths.AG_HOME, "config.toml")    # its settings by itself, to ask for one -- its CLIs never
    with open(cfg, encoding="utf-8") as fh:             # found (NO_MODEL_CLI), so no test reaches a real model
        lines = fh.read().splitlines()
    with open(cfg, "w", encoding="utf-8") as fh:
        fh.write("\n".join(set_keys(lines, "policies.llm", {
            "model": "claude-code/sonnet", "claude_command": NO_MODEL_CLI, "codex_command": NO_MODEL_CLI})) + "\n")
    _avatars()
    return home


def add_group(group: str, actors: Sequence[Actor], cwd: str) -> None:
    """Group `group` added to the home built and pointed at (`build`'s), its actors stored as build stores its own, at
    the same clock, each given its avatar."""
    _store(group, actors, cwd)
    _avatars()


def _store(group: str, actors: Sequence[Actor], cwd: str) -> None:
    """Group `group` made in the home pointed at, and its actors stored through the calls ag's hooks make, the clock
    held at AT."""
    from ag.ag_harness.server import serve
    from ag.ag_harness.server.__main__ import server_for
    from ag.ag_harness.store import paths
    from ag.integrations.tools.ag_orchestrator import records

    os.makedirs(os.path.join(paths.TRACE_DIR, group))
    with open(os.path.join(paths.TRACE_DIR, group, "gatherer.toml"), "w") as fh:
        fh.write('policy = "proactive_context_manager"\n')
    server = server_for()
    ids = itertools.count(1)

    def ask(request):
        out = io.StringIO()
        serve(server, [json.dumps(dict(request, id=next(ids)))], out)
        got = [json.loads(line) for line in out.getvalue().splitlines()]
        if not got or "error" in got[0]:
            raise RuntimeError(f"{request.get('op')}: {got}")
        return got[0]

    clock = itertools.count()

    def now() -> float:                                 # a quarter second on for each time asked, from AT
        return AT + next(clock) * 0.25

    def stamp() -> str:                                 # the store's own clock (operations._now)
        return datetime.datetime.fromtimestamp(now(), datetime.timezone.utc).isoformat()

    with unittest.mock.patch("time.time", now), \
            unittest.mock.patch("ag.ag_harness.store.operations._now", stamp):
        for channel, harness, version, name, recap in actors:
            with open(os.path.join(FIXTURES, harness, version, "conversation.json"), encoding="utf-8") as fh:
                history = _answered(json.load(fh)["history"])
            props = {"channel": channel}
            got = ask({"op": "rewrite", "gatherer": group, "properties": props, "cwd": cwd,
                       "events": _adaptor(harness).to_events(history)})
            said = [records.model_call("turn", harness, version, got.get("read_id"))]
            if recap:
                said.append(records.recap(recap))
            if name:
                said.append(records.name(name, "user"))
            ask({"op": "insert", "gatherer": group, "properties": props, "events": said})


def _avatars() -> None:
    """Each actor of the home pointed at given its avatar now (one it has kept), and the line it says."""
    from agent_layer.api import local                   # each actor's avatar given now, and the line it says chosen
    from application_layer.server import avatars     # by a fixed seed: the dashboard keeps them, not choosing anew
    random.seed(0)
    avatars.assign(local.alone().home_agents())


def conn(group: str) -> sqlite3.Connection:
    """ag's database of `group` in the home pointed at, open: for a test to read its events (`events`, `event_types`)."""
    from ag.ag_harness.store import schema
    return schema.connection(group)


class HomeBase(unittest.TestCase):
    """A test with a home of its own (module doc): group `g`, actors c1 (Codex) and c2 (Claude Code). `self.home` its
    folder, Galaxia's home; `self.ag_home` ag's in it; `self.hosts` the app hosts it made (closed in tearDown);
    `serving(httpd)` a platform it serves on it."""

    GROUP = "g"
    ACTORS: Sequence[Actor] = TEST_ACTORS

    def setUp(self):
        from ag.ag_harness.store import paths
        from agent_layer.api import where
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = paths.TRACE_DIR, paths.AG_HOME, where.home()
        home = os.path.join(self.tmp.name, "home")
        self.env = unittest.mock.patch.dict(os.environ, {"GALAXIA_HOME": home, "AG_HOME": os.path.join(home, "ag")})
        self.env.start()
        for name in ("AG_ACTOR", "AG_DASHBOARD"):      # never the session's own the tests run in
            os.environ.pop(name, None)
        with contextlib.redirect_stderr(io.StringIO()):  # (ag's word on each event it stores)
            self.home = build(home, self.GROUP, self.ACTORS, cwd=self.tmp.name)
        self.ag_home = os.path.join(self.home, "ag")
        self.hosts = []                                  # apps' hosts a test makes: closed in tearDown
        self.stops = []                                  # what a test serves on the home: stopped in tearDown

    def tearDown(self):
        # Before the home goes: what writes in it stopped -- a dashboard the test serves, its apps' backends (an app in
        # its own process among them), the hosts' writes of what they were handed.
        for stop in reversed(self.stops):
            stop()
        for h in self.hosts:
            h.close()
        from ag.ag_harness.store import paths
        from agent_layer.api import where
        paths.TRACE_DIR, paths.AG_HOME, home = self.saved
        where.point_at(home)
        self.env.stop()
        self.tmp.cleanup()

    def before_home_goes(self, fn) -> None:
        """`fn` -- what stops something that writes in the test's home -- run before the home goes (tearDown), or, the
        test failing before its tearDown, in the cleanups. Once, whichever comes first."""
        done = []

        def once():
            if not done:
                done.append(True)
                fn()
        self.stops.append(once)
        self.addCleanup(once)

    def data_folder(self, app: str) -> str:
        """Where app `app`'s data folder is in the test's home: <home>/apps/<app>/data (the platform makes it as
        the app first asks for it: Dashboard.data_folder)."""
        from application_layer.installer import installing
        return installing.data_path(self.home, app)

    def serving(self, httpd) -> None:
        """A platform the test serves on its home (server.serve, its serve_forever started): shut down and closed
        before the home goes."""
        self.before_home_goes(lambda: (httpd.shutdown(), httpd.server_close()))

    def conn(self, group: Optional[str] = None) -> sqlite3.Connection:
        return conn(group or self.GROUP)


__all__ = ["AT", "NOW", "GATHERER", "CWD", "NO_MODEL_CLI", "ACTORS", "TEST_ACTORS", "build", "add_group", "point_at",
           "conn", "HomeBase"]
