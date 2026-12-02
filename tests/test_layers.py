"""The layers' import rules (DESIGN.md, "Two layers"; "Step 19b"), checked on every module's imports, at any depth -- an
import inside a function counts as much as one at the top.

    ag, galaxia           import nothing of the application layer (application_layer), nor of agent_layer/ (since
                          step 19b only the edit guard's old path: a script, for the agents launched before it)
    the application layer imports of galaxia only core (galaxia.core), its libraries of no layer (galaxia.utils) and
                          AgentAPI (galaxia.agents.api, and its contract, galaxia.agents.protocols), and of AgentAPI
                          never the tests' way to the agent side behind it (galaxia.agents.api.local.testing), nor
                          reaches its parts (`.parts`); and nothing of ag -- in every one of its packages (cli, server,
                          installer, interface, sdk, testing), at any depth; nor names the agent layer's own folder of
                          the home, <home>/agent_layer/, nor its database (step 13: its store's)
    model                 galaxia/agents/model (step 19b): the agent layer's typed records, which every part of it
                          imports, import the standard library alone -- no part of the agent layer, no I/O
    api                   galaxia/agents/api (step 19b): AgentAPI, the boundary -- no part of the agent layer imports
                          it; the agent service (service.py) serves it
    the agent layer's parts  galaxia/agents/ (step 19b, phase 6): no cycle between runtime, state, coordination and
                          context; the doing side (every part but the view and AgentAPI) never imports the view nor
                          AgentAPI; the parts made and handed to one another in service.py alone, and no module but
                          it sets another module's attribute (no module-level wiring); no folder of the list named
    state                 galaxia/agents/state (step 20b): the reducer, its follower and the log's events after a row,
                          alone -- it imports of Galaxia only the model, the store and the utilities, and of the rest
                          the standard library
    utils                 galaxia/utils/ (step 20, its first part): plain libraries of no layer -- a utility imports
                          nothing of Galaxia but other utilities, and of the rest the standard library and what
                          pyproject.toml declares; any layer, and ag, may import one; the supervisor only
                          galaxia.utils.terminal and galaxia.utils.processes, which import the standard library alone;
                          nothing imports a module left at a utility's old place for processes started before it moved
                          (FORWARDERS)
    core                  galaxia/core (step 18): imports nothing of the layers above it -- application_layer, ag,
                          galaxia.agents -- which both reach it the same way; and the supervisor, galaxia/core/supervisor,
                          run as a script by its path (never imported), imports nothing of Galaxia but its two
                          standard-library utilities, not even core: galaxia/core/__init__.py imports nothing
    rpc, services         galaxia/utils/rpc (step 22.1), the one request protocol: the standard library alone, nothing of
                          Galaxia but itself; galaxia/core/services, the declared services, pools and jobs: of Galaxia
                          only core and the utilities
    the top level         holds no Python package of Galaxia's but ag, galaxia, application_layer, tests and tests/context
                          (ag's), and agent_layer's one script: what is added goes into one of them (Galaxia comes
                          with no app: each is a repository of its own)

Each rule has a list of the imports still allowed while the code moves (DESIGN.md, "Plan"). An entry is a known
exception, not a permission: the test fails when a new one appears, and also when a listed one is gone, so the list is
kept to what is still true and only shrinks.
"""

import ast
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WIRE = "galaxia.agents.protocols.agent_api"     # AgentAPI's wire types, generated: the view and api/local map to them

AG = ("galaxia",)                                    # the agent layer, core, the supervisor, the utilities, the command
APPLICATION = ("application_layer",)                 # the server, the installer, galaxia_app's folder, the harness
# The application layer's packages: each folder of application_layer that holds Python.
APPLICATION_PACKAGES = {"server", "installer", "interface", "sdk", "testing"}
GALAXIA = APPLICATION
#: `galaxia`, the one command (galaxia/cli/): the one code that knows every layer (DESIGN.md, "Steps 16-21", 3.1) --
#: its platform's commands start, stop and restart the platform (platform.py, supervised.py).
COMMAND = os.path.join("galaxia", "cli")

# Imports still allowed, (the importing file, the package it imports): none since step 19b (the agent layer is
# galaxia/agents/ whole; ag starts no platform, the apps' pollers reach it through its entry points, `ag.pollers`).
AG_STILL_IMPORTS = set()
# What the application layer still imports of galaxia's agents besides AgentAPI, (the importing file, the module).
APPLICATION_STILL_IMPORTS = {
    # the test harness builds a test's home with the context code itself (step 21: ag's code is the agent layer's) --
    # its paths, its schema, its home's settings, the context service's ops (in the test's process) -- and does the
    # context side's insert in the test's process (insert_here)
    ("application_layer/testing/apps.py", "galaxia.agents.context.home.__main__"),
    ("application_layer/testing/apps.py", "galaxia.agents.context.store.paths"),
    ("application_layer/testing/home.py", "galaxia.agents.context.home"),
    ("application_layer/testing/home.py", "galaxia.agents.context.store.paths"),
    ("application_layer/testing/home.py", "galaxia.agents.context.store.schema"),
    ("application_layer/testing/home.py", "galaxia.agents.context.service"),
}
# What the application layer still imports of ag and galaxia, (the importing file, the package it imports): the
# test harness alone, which stays so. The server knows harnesses through AgentAPI (`harnesses`, `start` with none named,
# an EDIT hook the agent layer runs as each harness takes one).
APPLICATION_STILL_IMPORTS_AG = {
    # the harness builds a test's home with ag's own code -- its hooks' server, its adaptors, its paths and keys -- and
    # does `ag home insert` in the test's process (insert_here)
    ("application_layer/testing/home.py", "galaxia"),          # the harnesses' adaptors, the context code
    ("application_layer/testing/apps.py", "galaxia"),
    ("application_layer/testing/serve.py", "galaxia"),         # the command's supervised start (galaxia.cli)
}
# The modules of the application that open the agent layer's database: none since step 21's home move took the list's
# folders (step 19b, phase 4: folders/kept.py, until then) into the platform's own.
STILL_OPENS: set = set()
# The agent side's parts (galaxia/agents/api/local/parts.py): a route reaches agents through `srv.agent_api`, never
# these, which the Server no longer holds. (The hub, `srv.hub`, is the application's own: hub.py.)
SERVER_PARTS = {"sessions", "coordination", "known", "calls", "listener", "fallback"}
ROUTES_STILL_USE = set()
# The Python packages at the top level: the application layer, ag (until step 21 moves it), galaxia (the agent layer,
# core, the supervisor), the tests: Galaxia's and ag's (tests/context, its CI job of their own); and agent_layer/, which
# holds one script: the edit guard's old path, which agents launched before step 19b run by it.
TOP_LEVEL = {"galaxia", "application_layer", "tests", "tests/context",
             "apps"}            # the shipped apps: File activity's context source is Python (step 20)
# Folders that hold no Python of the repository's: made by a tool (an install, a build), never committed.
MADE = ("node_modules", "__pycache__", "build", "dist")


def _files(package):
    top = os.path.join(ROOT, package)
    for folder, dirs, files in os.walk(top):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", "node_modules", "static", "vendor")]
        for name in files:
            if name.endswith(".py"):
                yield os.path.join(folder, name)


def _is_module(dotted):
    path = os.path.join(ROOT, *dotted.split("."))
    return os.path.isfile(path + ".py") or os.path.isfile(os.path.join(path, "__init__.py"))


def _imported(path):
    """The absolute modules `path` imports, anywhere in it: `from application_layer.server import tasks` imports
    application_layer.server.tasks, `from application_layer.installer import finding` application_layer.installer."""
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            for alias in node.names:
                name = f"{node.module}.{alias.name}"
                yield name if _is_module(name) else node.module


def _imported_relative_too(path):
    """`_imported`'s modules, and those its relative imports name, made absolute by where `path` is: `from .processes
    import alive` in galaxia/agents/context/store/operations.py imports galaxia.agents.context.store.processes."""
    yield from _imported(path)
    package = os.path.relpath(os.path.dirname(path), ROOT).split(os.sep)
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), path)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level > 0:
            base = package[:len(package) - (node.level - 1)]
            head = ".".join(base + ([node.module] if node.module else []))
            for alias in node.names:
                name = f"{head}.{alias.name}"
                yield name if _is_module(name) else head


def _made(name):
    return name.startswith(".") or name in MADE or name.endswith(".egg-info")


def _holds_python(top):
    """Whether the folder `top` holds a Python module, at any depth (but in what a tool made)."""
    for folder, dirs, files in os.walk(top):
        dirs[:] = [d for d in dirs if not _made(d)]
        if any(name.endswith(".py") for name in files):
            return True
    return False


def _top(module):
    return module.split(".")[0]


def _crossings(packages, forbidden, allowed=lambda module: False, precise=False):
    """{(file, the forbidden package it imports)} for every module of `packages`; `precise`: the module it imports."""
    found = set()
    for package in packages:
        for path in _files(package):
            rel = os.path.relpath(path, ROOT)
            for module in _imported(path):
                if _top(module) in forbidden and not allowed(module):
                    found.add((rel, module if precise else _top(module)))
    return found


class LayersTest(unittest.TestCase):
    def assertOnly(self, found, still_allowed):
        new = sorted(found - still_allowed)
        gone = sorted(still_allowed - found)
        self.assertFalse(new, f"imports across the layers: {new}")
        self.assertFalse(gone, f"no longer imported, so take them off the list: {gone}")

    def test_nothing_else_at_the_top_level_is_a_python_package(self):
        found = {name for name in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, name)) and not _made(name)
                 and _holds_python(os.path.join(ROOT, name))}
        self.assertEqual(found - TOP_LEVEL, set(), f"Python at the top level besides {sorted(TOP_LEVEL)}: it goes into "
                                                   "one of them")

    def test_galaxia_imports_nothing_of_the_application_but_its_command(self):
        """galaxia/ imports nothing of application_layer but `galaxia`, the one command (COMMAND), which knows every
        layer."""
        found = {(f, m) for f, m in _crossings(AG, GALAXIA) if not f.startswith(COMMAND + os.sep)}
        self.assertOnly(found, AG_STILL_IMPORTS)

    def test_ag_is_gone(self):
        """Step 21: ag's code is the agent layer's (galaxia/agents/context/) and the command's (galaxia/cli/); no ag/,
        no agent_layer/ (the edit guard's old path, for agents from before step 19b: none outlives step 21's restart)."""
        for gone in ("ag", "agent_layer", "ag_tests", "harness_kit"):
            self.assertFalse(os.path.exists(os.path.join(ROOT, gone)), gone)

    def test_the_application_never_opens_the_agent_layer_s_own_folder(self):
        """The agent layer's data is its own (step 13): its folder of Galaxia's home, <home>/agents/ -- its database,
        its files -- is known to the agent layer's store alone, which the application never imports; and no module of
        the application names it, nor its database, to reach it by a path of its own (its words: a docstring may say
        where it is). STILL_OPENS, the exceptions, is empty since step 21's home move took the list's folders into the
        platform's database."""
        from galaxia.core import home as own
        found = set()
        for package in APPLICATION:
            for path in _files(package):
                rel = os.path.relpath(path, ROOT)
                if rel in STILL_OPENS:
                    continue
                with open(path, encoding="utf-8") as fh:
                    tree = ast.parse(fh.read(), path)
                docs = {id(n.body[0].value) for n in ast.walk(tree)
                        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body
                        and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
                # (its folder's name, "agents", is a word the platform says everywhere: named as a part of a path, it
                # is an argument of os.path.join)
                joined = {id(a) for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                          and n.func.attr == "join" for a in n.args}
                for node in ast.walk(tree):
                    if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs and (
                            (node.value == own.AGENT_FOLDER and id(node) in joined) or own.AGENT_DATABASE in node.value
                            or f"/{own.AGENT_FOLDER}/" in node.value):
                        found.add((rel, node.value))
        self.assertEqual(found, set())
        for rel in STILL_OPENS:                          # the exception is still one (else: off the list)
            with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
                self.assertIn(f'"{own.AGENT_FOLDER}"', fh.read(), rel)

    def test_the_agent_layer_imports_nothing_of_the_platform_s_folders(self):
        """The list's folders are the platform's (step 19b, phase 4): no part of the agent layer keeps, reads or names a
        module of them -- it is told each coordinator agent's scope."""
        found = {(os.path.relpath(path, ROOT), m) for path in _files(os.path.join("galaxia", "agents"))
                 for m in _imported(path) if m.startswith("application_layer")}
        self.assertEqual(found, set())
        gone = [n for n in ("folders", "gatherer_folders", "coordinators", "group_admin")
                if os.path.exists(os.path.join(ROOT, "galaxia", "agents", "coordination", n + ".py"))]
        self.assertEqual(gone, [], "the agent layer's folders: the platform's (application_layer/server/folders/)")

    def test_the_application_layer_uses_only_agent_api(self):
        """Of galaxia's agents, the application imports AgentAPI (galaxia.agents.api) and its contract alone (step
        22.3: galaxia.agents.protocols, its data and what is generated of it)."""
        found = set()
        for package in APPLICATION:
            for path in _files(package):
                for module in _imported(path):
                    if (module == "galaxia.agents" or module.startswith("galaxia.agents.")) and not (
                            module == "galaxia.agents.api" or module.startswith("galaxia.agents.api.")
                            or module == "galaxia.agents.protocols" or module.startswith("galaxia.agents.protocols.")) \
                            and not module.startswith("galaxia.agents.harnesses"):     # (the harness: listed below)
                        found.add((os.path.relpath(path, ROOT), module))
        self.assertOnly(found, APPLICATION_STILL_IMPORTS)

    def test_the_application_layer_imports_nothing_of_ag(self):
        """Every package of the application layer, walked to any depth: none imports ag or galaxia but core (galaxia.core:
        both layers reach it the same way), the libraries of no layer (galaxia.utils) and AgentAPI, besides the known
        exceptions above. Its packages are found, not assumed,
        so a package added -- or one gone -- is seen."""
        top = os.path.join(ROOT, "application_layer")
        found = {name for name in os.listdir(top) if os.path.isdir(os.path.join(top, name)) and not _made(name)
                 and _holds_python(os.path.join(top, name))}
        self.assertEqual(found, APPLICATION_PACKAGES)
        def core_or_api(module):
            return any(module == p or module.startswith(p + ".")
                       for p in ("galaxia.core", "galaxia.utils", "galaxia.agents.api", "galaxia.agents.protocols"))
        self.assertOnly(_crossings(APPLICATION, AG, allowed=core_or_api), APPLICATION_STILL_IMPORTS_AG)

    def test_core_imports_nothing_of_the_layers_above(self):
        """galaxia/core: nothing of application_layer, ag, nor galaxia's agents."""
        found = set()
        for path in _files(os.path.join("galaxia", "core")):
            for module in _imported(path):
                if _top(module) in GALAXIA or module == "galaxia.agents" or module.startswith("galaxia.agents."):
                    found.add((os.path.relpath(path, ROOT), module))
        self.assertEqual(found, set())

    def test_the_model_imports_nothing_but_the_standard_library(self):
        """galaxia/agents/model: the records the agent layer's parts pass one another, each part importing them -- so
        they import none of the parts, nor anything but the standard library (and one another)."""
        import sys
        stdlib = set(sys.stdlib_module_names)
        own = "galaxia.agents.model"
        found = {(os.path.relpath(path, ROOT), module) for path in _files(os.path.join("galaxia", "agents", "model"))
                 for module in _imported(path)
                 if _top(module) not in stdlib and module != own and not module.startswith(own + ".")}
        self.assertEqual(found, set())

    def test_no_part_of_the_agent_layer_imports_its_api(self):
        """AgentAPI (galaxia/agents/api) is the agent layer's boundary: the application imports it, the agent service
        serves it (service.py), and no part of the agent layer imports it -- the model holds what they share -- but the
        view, which makes the wire's types of the domain's (WIRE: that module alone)."""
        found = set()
        view = os.path.join("galaxia", "agents", "view") + os.sep
        for path in _files(os.path.join("galaxia", "agents")):
            rel = os.path.relpath(path, ROOT)
            if rel.startswith(os.path.join("galaxia", "agents", "api") + os.sep) or \
                    rel == os.path.join("galaxia", "agents", "service.py"):
                continue
            found |= {(rel, m) for m in _imported(path) if (m == "galaxia.agents.api" or m.startswith("galaxia.agents.api."))
                      and not (rel.startswith(view) and m == WIRE)}
        self.assertEqual(found, set())

    def test_the_view_and_api_local_alone_import_the_wire(self):
        """The wire's types (protocols/agent_api.py, generated from AgentAPI's data: DESIGN.md, "Step 20c") are made of the
        domain's, and the domain's of them, by the view and api/local alone -- the rest of api/ declares and carries
        them -- so the doing side, the model and the agent service name none of them."""
        allowed = (os.path.join("galaxia", "agents", "view") + os.sep, os.path.join("galaxia", "agents", "api") + os.sep)
        found = {(os.path.relpath(path, ROOT), m) for path in _files(os.path.join("galaxia", "agents"))
                 if not os.path.relpath(path, ROOT).startswith(allowed)
                 for m in _imported(path) if m == WIRE or m.startswith(WIRE + ".")}
        self.assertEqual(found, set())

    def test_the_supervisor_imports_nothing_of_galaxia(self):
        """galaxia/core/supervisor: the standard library alone, and of Galaxia only its two standard-library utilities
        (galaxia/utils/terminal, galaxia/utils/processes: step 20) -- it runs as a script, changing it ends every
        agent. Nothing imports it (it is run by its path: core's client's SUPERVISOR), and core's package file imports
        nothing: so none of core is loaded in it."""
        import sys
        stdlib = set(sys.stdlib_module_names)
        found = {(os.path.relpath(path, ROOT), module) for path in _files(SUPERVISOR)
                 for module in _imported(path) if _top(module) not in stdlib
                 and not any(module == u or module.startswith(u + ".") for u in SUPERVISOR_UTILS)}
        self.assertEqual(found, set())
        dotted = SUPERVISOR.replace(os.sep, ".")
        importers = {os.path.relpath(path, ROOT) for package in AG + APPLICATION + ("tests",)
                     for path in _files(package) for module in _imported_relative_too(path)
                     if module == dotted or module.startswith(dotted + ".")}
        self.assertEqual(importers, set())
        self.assertEqual(set(_imported_relative_too(os.path.join(ROOT, "galaxia", "core", "__init__.py"))), set())

    def test_the_supervisor_run_as_a_script_loads_nothing_of_core(self):
        """As core's client starts it (`python -I -S <its path>`): of Galaxia, its utilities' packages alone."""
        import subprocess
        import sys
        script = os.path.join(ROOT, SUPERVISOR, "supervisor.py")
        from galaxia.core.clients import supervisor as client
        self.assertEqual(os.path.realpath(client.SUPERVISOR), os.path.realpath(script))
        probe = ("import runpy, sys\nsys.argv = ['supervisor.py', '--help']\ntry:\n"
                 f"    runpy.run_path({script!r}, run_name='__main__')\nexcept SystemExit:\n    pass\n"
                 "print(sorted(m for m in sys.modules if m == 'galaxia' or m.startswith('galaxia.')))")
        got = subprocess.run([sys.executable, "-I", "-S", "-c", probe], capture_output=True, text=True, timeout=60)
        loaded = eval(got.stdout.strip().splitlines()[-1])
        self.assertTrue(loaded, got.stderr)
        self.assertEqual([m for m in loaded if m not in ("galaxia", "galaxia.utils") and not any(
            m == u or m.startswith(u + ".") for u in SUPERVISOR_UTILS)], [])

    def test_the_daemon_is_the_agent_layer_s_and_its_client_agentapi_s(self):
        """The agent layer's daemon (galaxia/agents/service.py) is agent layer: the application starts it as a process, and
        reaches it through galaxia.agents.api's client (client.py), which imports neither the daemon nor the
        application."""
        daemon = os.path.join(ROOT, "galaxia", "agents", "service.py")
        self.assertEqual({m for m in _imported(daemon) if _top(m) in APPLICATION}, set())
        client = os.path.join(ROOT, "galaxia", "agents", "api", "client.py")
        self.assertEqual({m for m in _imported(client) if _top(m) in APPLICATION or m.startswith("galaxia.agents.service")},
                         set())
        found = {(os.path.relpath(path, ROOT), module) for package in APPLICATION for path in _files(package)
                 for module in _imported(path) if module.startswith("galaxia.agents.service")}
        self.assertEqual(found, set())

    def test_the_application_never_reaches_the_agent_side_behind_agent_api(self):
        found = set()
        for package in APPLICATION:
            for path in _files(package):
                rel = os.path.relpath(path, ROOT)
                with open(path, encoding="utf-8") as fh:
                    tree = ast.parse(fh.read(), path)
                found |= {(rel, "galaxia.agents.api.local.testing") for module in _imported(path)
                          if module.startswith("galaxia.agents.api.local.testing")}
                found |= {(rel, node.attr) for node in ast.walk(tree)
                          if isinstance(node, ast.Attribute) and node.attr in ("parts", "_local")}
        self.assertEqual(found, set())

    def test_routes_reach_agents_through_agent_api_not_the_servers_parts(self):
        found = set()
        for path in _files(os.path.join("application_layer", "server")):
            rel = os.path.relpath(path, ROOT)
            if rel == os.path.join("application_layer", "server", "server.py"):
                continue                                      # it makes them
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr in SERVER_PARTS and \
                        isinstance(node.value, ast.Name) and node.value.id == "srv":
                    found.add((rel, node.attr))
        self.assertOnly(found, ROUTES_STILL_USE)


# ---------------------------------------------------------------- the agent layer's parts (step 19b, phase 6)

AGENTS = os.path.join("galaxia", "agents")
#: The agent layer's parts (DESIGN.md, "Step 19b": the structure after): each a package of galaxia/agents/, and the
#: agent service, service.py, which builds them and wires them.
PARTS = ("model", "store", "harnesses", "runtime", "state", "coordination", "context", "view", "api", "protocols")
#: The doing side: every part but the view and AgentAPI. None of them imports the view (nor AgentAPI): what they read of
#: agents from the view -- coordination's records of a group's agents -- they are given, where the service wires them.
DOING = ("model", "store", "harnesses", "runtime", "state", "coordination", "context")
#: Among these, no cycle: each may import those after it in some order, never back.
NO_CYCLES = ("runtime", "state", "coordination", "context")
#: Where a part is made and handed to another: the service alone (`build`, `start_watching`, `shutdown`). Each is the
#: class (or function) that makes one of the agent side's parts; made in its own module, a test, or service.py only.
PARTS_MADE = {"Sessions", "Coordination", "RingsHub", "Kept", "CallLog", "Follower", "Listener", "Fallback",
              "LogFollower", "Records"}
#: Made elsewhere all the same, and why (an entry the test finds gone fails it, so the list only shrinks).
MADE_ELSEWHERE = {
    # the replay tool's own follower: it reads a home once, read-only, and keeps nothing (`python -m ...view.replay`)
    (os.path.join(AGENTS, "view", "replay.py"), "Follower"),
    # AgentAPI over no platform's parts (api/local's `alone`): its `state` and `changes` read by a follower of its own
    (os.path.join(AGENTS, "api", "local", "feeds.py"), "Follower"),
    # the context model's clients' log of their own calls (context/llm/calllog.py's CallLog: of the policies' model
    # calls, no part of the agent side -- the view's CallLog, a part, is another class of the same name)
    (os.path.join(AGENTS, "context", "llm", "cli_client.py"), "CallLog"),
    (os.path.join(AGENTS, "context", "llm", "litellm_client.py"), "CallLog"),
}
#: A module of the agent layer that sets another module's attribute: none but the service's -- the one place the
#: process's switches are flipped -- and these, each said why (the list only shrinks).
SETS_ELSEWHERE = {
    # the replay tool's read-only guard: agent.db's writes and any open of the home not read-only refused while it runs
    (os.path.join(AGENTS, "view", "replay.py"), "store.write"),
    (os.path.join(AGENTS, "view", "replay.py"), "store.transaction"),
    (os.path.join(AGENTS, "view", "replay.py"), "sqlite3.connect"),
    # a library's own switch: LiteLLM's debug lines off, as its client is made (the context model's)
    (os.path.join(AGENTS, "context", "llm", "litellm_client.py"), "litellm.suppress_debug_info"),
    # the context's background worker, its own process: its stdout the protocol's, any print sent to its log
    (os.path.join(AGENTS, "context", "worker", "__main__.py"), "sys.stdout"),
}
#: State (step 20b): the reducer, its follower and the log's events after a row -- each module of it imports of Galaxia
#: only the model, the store (and state itself) and the utilities (galaxia.utils), and of the rest the standard library.
#: (core: the home's paths and the log's read schema -- step 20c's rule)
STATE_IMPORTS_ONLY = ("galaxia.agents.model", "galaxia.agents.store", "galaxia.agents.state", "galaxia.utils",
                      "galaxia.core")
#: What it imports besides, each said why (the list only shrinks: empty since step 20c, the reducer handed each
#: harness's info by what runs it, step.py's `Lookup`).
STATE_STILL_IMPORTS: set = set()
#: The list's folders are the platform's (phase 4): the agent layer names none of their tables or records -- but these,
#: each said why (the list only shrinks).
FOLDER_WORDS = {"folder", "folders", "filed", "gatherer_folders", "gatherers_filed", "folders_in_home"}
LIST_WORDS = FOLDER_WORDS - {"folder"}  # a module or function may say "folder": a folder on disk (own.py's, a harness's)
FOLDERS_STILL_NAMED = {
    # the application's records of its list's folders are in the log until step 21's home move: read as no conversation
    # (the agent layer's catalog of event types names them, PLATFORM_RECORDS)
    (os.path.join(AGENTS, "model", "event_types.py"), "folder"),
    (os.path.join(AGENTS, "model", "event_types.py"), "filed"),
    # the field `galaxia actors list` and `show` give each actor, None here: the platform fills it (folders/actors.py)
    (os.path.join(AGENTS, "coordination", "reach.py"), "folder"),
}
#: galaxia/utils/ (DESIGN.md, "Utilities: `galaxia/utils/`, the plan"): the plain libraries of no layer. A utility
#: imports nothing of Galaxia but other utilities, and of the rest the standard library and the packages pyproject.toml
#: declares; core, the agent layer, the platform and ag may import one. The supervisor imports of Galaxia only these
#: two, which import the standard library alone.
UTILS = os.path.join("galaxia", "utils")
SUPERVISOR_UTILS = ("galaxia.utils.terminal", "galaxia.utils.processes")
#: Where the supervisor is: core's (step 21 moved it from galaxia/supervisor), run as a script by its path
SUPERVISOR = os.path.join("galaxia", "core", "supervisor")
#: The one request protocol (step 22.1), and core's declared services, pools and jobs over it
RPC = os.path.join("galaxia", "utils", "rpc")
SERVICES = os.path.join("galaxia", "core", "services")
#: A module left at a utility's old place, for the processes started before it moved, which import it lazily (a module
#: path an agent's launch settings name would be one too): the module it forwards to. Nothing in the tree imports one;
#: each is deleted once the live platform has restarted what imports it (the entry's note).
FORWARDERS = {
    # (none now: step 20's second part deleted galaxia/agents/context/store/processes.py, the live platform having run the
    # first part's restart)
}


def _part(module):
    """The agent layer's part `module` is of ("service" for the service), None for none."""
    p = module.split(".")
    if p[:2] != ["galaxia", "agents"] or len(p) < 3:
        return None
    return p[2]


def _part_of_path(rel):
    p = rel.split(os.sep)
    if p[:2] != ["galaxia", "agents"] or len(p) < 3:
        return None
    return p[2][:-3] if p[2].endswith(".py") else p[2]


def _agent_files():
    for path in _files(AGENTS):
        yield path, os.path.relpath(path, ROOT)


class AgentPartsTest(unittest.TestCase):
    """The agent layer's parts and how they reach one another (DESIGN.md, "Step 19b": Rules), checked on every
    module's imports at any depth."""

    assertOnly = LayersTest.assertOnly

    def edges(self):
        found = {}
        for path, rel in _agent_files():
            src = _part_of_path(rel)
            for module in _imported(path):
                dst = _part(module)
                if dst and src and dst != src:
                    found.setdefault((src, dst), set()).add((rel, module))
        return found

    def test_no_cycle_between_the_runtime_state_coordination_and_context(self):
        edges = {e for e in self.edges() if e[0] in NO_CYCLES and e[1] in NO_CYCLES}
        graph = {p: {d for s, d in edges if s == p} for p in NO_CYCLES}
        seen, path, cycles = set(), [], []

        def walk(p):
            if p in path:
                cycles.append(path[path.index(p):] + [p])
                return
            if p in seen:
                return
            seen.add(p)
            path.append(p)
            for q in sorted(graph[p]):
                walk(q)
            path.pop()
        for p in NO_CYCLES:
            walk(p)
        found = self.edges()
        self.assertEqual(cycles, [], "cycles: " + "; ".join(
            " -> ".join(c) + ": " + ", ".join(sorted(f"{f} imports {m}" for a, b in zip(c, c[1:])
                                                     for f, m in found[(a, b)]))
            for c in cycles))

    def test_the_doing_side_never_imports_the_view_nor_agent_api(self):
        found = sorted((f, m) for (s, d), lst in self.edges().items() if s in DOING and d in ("view", "api")
                       for f, m in lst)
        self.assertEqual(found, [])

    def test_every_module_is_of_a_part(self):
        top = os.path.join(ROOT, AGENTS)
        found = {n[:-3] if n.endswith(".py") else n for n in os.listdir(top) if not _made(n)
                 and (n.endswith(".py") or os.path.isdir(os.path.join(top, n)))} - {"__init__"}
        self.assertEqual(found, set(PARTS) | {"service"})

    def test_only_the_service_makes_the_parts_and_hands_them_on(self):
        """The agent side's parts are made in service.py alone (and in their own modules), so what one part is given of
        another is the service's to say."""
        found = set()
        for path, rel in _agent_files():
            if rel == os.path.join(AGENTS, "service.py"):
                continue
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), path)
            own = {n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}
            for n in ast.walk(tree):
                if isinstance(n, ast.Call):
                    name = n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id \
                        if isinstance(n.func, ast.Name) else None
                    if name in PARTS_MADE and name not in own:
                        found.add((rel, name))
        self.assertOnly(found, MADE_ELSEWHERE)

    def test_no_module_sets_another_s_attribute_but_the_service(self):
        """No module-level wiring: no part finds another through a module's attribute set from outside it -- the
        process's switches (actions.py's ENABLED, home_index.py's KEEP, launch.py's PLATFORM) are flipped by their own
        modules' calls, and the service alone calls them."""
        found = set()
        for path, rel in _agent_files():
            if rel == os.path.join(AGENTS, "service.py"):
                continue
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), path)
            bound = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Import):
                    bound |= {a.asname or a.name.split(".")[0] for a in n.names}
                elif isinstance(n, ast.ImportFrom):
                    bound |= {a.asname or a.name for a in n.names}
            for n in ast.walk(tree):
                targets = n.targets if isinstance(n, ast.Assign) else \
                    [n.target] if isinstance(n, (ast.AugAssign, ast.AnnAssign)) else []
                for t in targets:
                    for x in (t.elts if isinstance(t, ast.Tuple) else [t]):
                        if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id in bound:
                            found.add((rel, f"{x.value.id}.{x.attr}"))
        self.assertOnly(found, SETS_ELSEWHERE)

    def test_state_imports_only_the_model_and_the_store(self):
        """`state/` works out what each agent is doing (the reducer and its follower) and nothing else: what it reads of
        an agent's records is the store's, and what tells the platform of a change is the view's (step 20b)."""
        import sys
        stdlib = set(sys.stdlib_module_names)
        found = set()
        for path, rel in _agent_files():
            if _part_of_path(rel) != "state":
                continue
            for module in _imported_relative_too(path):
                if _top(module) in stdlib or any(module == p or module.startswith(p + ".") for p in STATE_IMPORTS_ONLY):
                    continue
                found.add((rel, module))
        self.assertOnly(found, STATE_STILL_IMPORTS)

    def test_the_agent_layer_names_no_folder_of_the_list(self):
        """Neither a module, function or class of it, nor a string naming one of the list's tables or records."""
        found = set()
        for path, rel in _agent_files():
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), path)
            for n in ast.walk(tree):
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value in FOLDER_WORDS:
                    found.add((rel, n.value))
                elif isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name.lower().strip("_") in LIST_WORDS:
                    found.add((rel, n.name))
            name = os.path.basename(rel)[:-3]
            if "folders" in name or name in LIST_WORDS:
                found.add((rel, name))
        self.assertOnly(found, FOLDERS_STILL_NAMED)


#: What the agent layer may know of files (step 20): its view reads the file activity app's records (`file_touched`)
#: and hands them on, a call's files read by the library (readings, who), and a call's words read for its line and its
#: kind (shell: the view's work.py, codex's code-mode scripts in its facts) -- nothing makes a file record, watches a
#: folder or tells a file's change: the app does (apps/file_activity/).
FILES_READ_BY = {"galaxia.utils.files.readings": ("galaxia/agents/view/",), "galaxia.utils.files.who": ("galaxia/agents/view/",),
                 "galaxia.utils.files.shell": ("galaxia/agents/view/", "galaxia/agents/harnesses/")}
#: Where the agent layer names the app's records: its view (reading them), the store's list of record types, and the
#: hooks' records' list.
FILE_RECORDS_NAMED_IN = ("galaxia/agents/view/", "galaxia/agents/store/log.py", "galaxia/agents/model/event_types.py",
                         "galaxia/agents/harnesses/records.py")
AGENT_LAYER_PACKAGES = (os.path.join("galaxia", "agents"),)


class AgentFilesTest(unittest.TestCase):
    """Nothing about files in the agent layer (step 20): the file activity app records what agents' calls did to files
    and tells a conversation's files' changes; the agent layer reads its records through its view."""

    assertOnly = LayersTest.assertOnly

    def test_the_agent_layer_reads_a_call_s_files_by_the_library_in_its_view_alone(self):
        found = set()
        for package in AGENT_LAYER_PACKAGES:
            for path in _files(package):
                rel = os.path.relpath(path, ROOT)
                for module in _imported(path):
                    if not (module == "galaxia.utils.files" or module.startswith("galaxia.utils.files.")):
                        continue
                    places = FILES_READ_BY.get(module)
                    if not (places and any(rel.startswith(p) for p in places)):
                        found.add((rel, module))
        self.assertOnly(found, set())

    def test_no_poller_nor_file_record_is_made_in_the_agent_layer(self):
        found = set()
        for package in AGENT_LAYER_PACKAGES:
            for path in _files(package):
                rel = os.path.relpath(path, ROOT)
                with open(path, encoding="utf-8") as fh:
                    text = fh.read()
                tree = ast.parse(text, path)
                for n in ast.walk(tree):
                    if isinstance(n, ast.ClassDef) and (n.name == "Poller" or n.name.endswith("Poller")):
                        found.add((rel, n.name))
                    if isinstance(n, ast.FunctionDef) and n.name in ("add_poller", "set_pollers", "gatherer_pollers",
                                                                     "build_poller"):
                        found.add((rel, n.name))
                if "file_touched" in text and not rel.startswith(FILE_RECORDS_NAMED_IN):
                    found.add((rel, "file_touched"))
        self.assertOnly(found, set())


class UtilsTest(unittest.TestCase):
    """galaxia/utils/: the plain libraries of no layer (step 20; an empty or absent package passes)."""

    def test_a_utility_imports_nothing_of_galaxia_but_other_utilities(self):
        found = set()
        for path in _files(UTILS) if os.path.isdir(os.path.join(ROOT, UTILS)) else []:
            for module in _imported(path):
                if _top(module) in GALAXIA + AG and not (module == "galaxia.utils" or module.startswith("galaxia.utils.")):
                    found.add((os.path.relpath(path, ROOT), module))
        self.assertEqual(found, set())

    def test_the_request_protocol_imports_the_standard_library_alone(self):
        """galaxia/utils/rpc (step 22.1): every service of every layer speaks it, and a plugin's process may load it
        -- nothing of Galaxia but itself, of the rest the standard library."""
        import sys
        stdlib = set(sys.stdlib_module_names)
        own = "galaxia.utils.rpc"
        found = {(os.path.relpath(path, ROOT), module) for path in _files(RPC) for module in _imported_relative_too(path)
                 if _top(module) not in stdlib and module != own and not module.startswith(own + ".")}
        self.assertEqual(found, set())
        self.assertTrue(os.path.isfile(os.path.join(ROOT, RPC, "__init__.py")))

    def test_core_s_services_import_of_galaxia_only_core_and_the_utilities(self):
        """galaxia/core/services (step 22.1): what runs every layer's processes knows none of them."""
        found = {(os.path.relpath(path, ROOT), module) for path in _files(SERVICES) for module in _imported(path)
                 if _top(module) in GALAXIA + AG and not any(module == p or module.startswith(p + ".")
                                                            for p in ("galaxia.core", "galaxia.utils"))}
        self.assertEqual(found, set())
        self.assertTrue(os.path.isfile(os.path.join(ROOT, SERVICES, "__init__.py")))

    def test_the_supervisor_s_utilities_are_the_standard_library_s_alone(self):
        import sys
        stdlib = set(sys.stdlib_module_names)
        found = set()
        for dotted in SUPERVISOR_UTILS:
            folder = os.path.join(ROOT, *dotted.split("."))
            paths = list(_files(os.path.join(*dotted.split(".")))) if os.path.isdir(folder) else \
                [folder + ".py"] if os.path.isfile(folder + ".py") else []
            for path in paths:
                for module in _imported(path):
                    if _top(module) not in stdlib and not module.startswith(dotted):
                        found.add((os.path.relpath(path, ROOT), module))
        self.assertEqual(found, set())

    def test_a_utility_imports_of_the_rest_the_standard_library_and_what_galaxia_declares(self):
        """Besides other utilities: the standard library, and the third-party packages pyproject.toml's dependencies
        name (watch.py's watchdog, on macOS) -- what a utility needs is installed with Galaxia."""
        import re
        import sys
        import tomllib
        with open(os.path.join(ROOT, "pyproject.toml"), "rb") as fh:
            declared = {re.split(r"[<>=!~;\[ ]", d, maxsplit=1)[0].lower().replace("-", "_")
                        for d in tomllib.load(fh)["project"]["dependencies"]}
        stdlib = set(sys.stdlib_module_names)
        found = set()
        for path in _files(UTILS) if os.path.isdir(os.path.join(ROOT, UTILS)) else []:
            for module in _imported(path):
                if _top(module) not in stdlib and _top(module) != "galaxia" and _top(module).lower() not in declared:
                    found.add((os.path.relpath(path, ROOT), module))
        self.assertEqual(found, set())

    def test_a_shipped_app_reaches_galaxia_only_through_its_sdk_and_the_utilities(self):
        """apps/ (a first party app's Python: File activity's context source, step 20): of Galaxia only the app SDK
        (galaxia_app, galaxia_interface) and the libraries of no layer (galaxia.utils) -- never core, the agent layer,
        the platform or ag ("Apps and context_sources never reach core or the agent layer directly")."""
        found = set()
        for path in _files("apps"):
            for module in _imported(path):
                top = _top(module)
                if (top in GALAXIA + AG and not (module == "galaxia.utils" or module.startswith("galaxia.utils.")
                                                 or module.startswith("application_layer.sdk")
                                                 or module.startswith("application_layer.interface"))):
                    found.add((os.path.relpath(path, ROOT), module))
        self.assertEqual(found, set())

    def test_nothing_imports_a_forwarder(self):
        """A module left at a utility's old place (FORWARDERS) is for the processes started before the move alone:
        nothing in the tree imports it, and it forwards to its utility."""
        forwarders = {old[:-3].replace(os.sep, ".") for old in FORWARDERS}
        found = set()
        for package in AG + APPLICATION + ("tests", "tests/context"):
            for path in _files(package):
                rel = os.path.relpath(path, ROOT)
                found |= {(rel, m) for m in _imported_relative_too(path) if m in forwarders}
        self.assertEqual(found, set())
        for old, new in FORWARDERS.items():
            self.assertTrue(os.path.isfile(os.path.join(ROOT, old)), f"{old}: gone, so off the list")
            self.assertIn(new, set(_imported(os.path.join(ROOT, old))), old)


if __name__ == "__main__":
    unittest.main()
