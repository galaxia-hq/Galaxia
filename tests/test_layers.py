"""The layers' import rules (DESIGN.md, "Two layers"; "Step 19b"), checked on every module's imports, at any depth -- an
import inside a function counts as much as one at the top.

    ag, galaxia           import nothing of the application layer (application_layer), nor of agent_layer/ (since
                          step 19b only the edit guard's old path: a script, for the agents launched before it)
    the application layer imports of galaxia only core (galaxia.core) and AgentAPI (galaxia.agents.api), and of AgentAPI
                          never the tests' way to the agent side behind it (galaxia.agents.api.local.testing), nor
                          reaches its parts (`.parts`); and nothing of ag -- in every one of its packages (cli, server,
                          installer, interface, sdk, testing), at any depth; nor names the agent layer's own folder of
                          the home, <home>/agent_layer/, nor its database (step 13: its store's)
    model                 galaxia/agents/model (step 19b): the agent layer's typed records, which every part of it
                          imports, import the standard library alone -- no part of the agent layer, no I/O
    api                   galaxia/agents/api (step 19b): AgentAPI, the boundary -- no part of the agent layer imports
                          it; the agent service (service.py) serves it
    core                  galaxia/core (step 18): imports nothing of the layers above it -- application_layer, ag,
                          galaxia.agents -- which both reach it the same way; and the supervisor, galaxia/supervisor,
                          imports nothing of Galaxia at all, not even core: the standard library alone
    the top level         holds no Python package of Galaxia's but ag, galaxia, application_layer, tests and ag_tests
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

AG = ("ag", "galaxia")
AGENT_LAYER = ("agent_layer",)                       # the edit guard's old path alone (step 19b)
APPLICATION = ("application_layer",)                 # the server, the installer, galaxia_app's folder, the harness
# The application layer's packages: each folder of application_layer that holds Python.
APPLICATION_PACKAGES = {"cli", "server", "installer", "interface", "sdk", "testing"}
GALAXIA = AGENT_LAYER + APPLICATION

# Imports still allowed, (the importing file, the package it imports): none since step 19b (the agent layer is
# galaxia/agents/ whole; ag starts no platform, the apps' pollers reach it through its entry points, `ag.pollers`).
AG_STILL_IMPORTS = set()
# What the application layer still imports of galaxia's agents besides AgentAPI, (the importing file, the module).
APPLICATION_STILL_IMPORTS = set()
# What the application layer still imports of ag and galaxia, (the importing file, the package it imports): the
# test harness alone, which stays so. The server knows harnesses through AgentAPI (`harnesses`, `start` with none named,
# an EDIT hook the agent layer runs as each harness takes one).
APPLICATION_STILL_IMPORTS_AG = {
    # the harness builds a test's home with ag's own code -- its hooks' server, its adaptors, its paths and keys -- and
    # does `ag home insert` in the test's process (insert_here)
    ("application_layer/testing/home.py", "ag"),
    ("application_layer/testing/home.py", "galaxia"),          # the harnesses' adaptors (galaxia/agents/harnesses/)
    ("application_layer/testing/apps.py", "ag"),
}
# The one module of the application that opens the agent layer's database (step 19b, phase 4): the list's folders kept
# where they were -- its tables of the folders above groups, `sessions.over` -- until step 21's home move; deleted then.
STILL_OPENS = {os.path.join("application_layer", "server", "folders", "kept.py")}
# The agent side's parts (galaxia/agents/api/local/parts.py): a route reaches agents through `srv.agent_api`, never
# these, which the Server no longer holds. (The hub, `srv.hub`, is the application's own: hub.py.)
SERVER_PARTS = {"sessions", "crew", "known", "calls", "listener", "fallback"}
ROUTES_STILL_USE = set()
# The Python packages at the top level: the application layer, ag (until step 21 moves it), galaxia (the agent layer,
# core, the supervisor), the tests: Galaxia's and ag's (ag_tests, its CI job of their own); and agent_layer/, which
# holds one script: the edit guard's old path, which agents launched before step 19b run by it.
TOP_LEVEL = {"ag", "galaxia", "agent_layer", "application_layer", "tests", "ag_tests"}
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

    def test_ag_imports_nothing_of_galaxia(self):
        self.assertOnly(_crossings(AG, GALAXIA), AG_STILL_IMPORTS)

    def test_agent_layer_holds_the_edit_guard_s_old_path_alone(self):
        """agent_layer/ (step 19b): the edit guard's path for the agents launched before it, a script running the guard
        where it is now -- nothing else, and nothing imports it."""
        found = {os.path.relpath(p, ROOT) for p in _files("agent_layer")}
        self.assertEqual(found, {os.path.join("agent_layer", "runtime", "edit_guard.py")})
        self.assertFalse(os.path.exists(os.path.join(ROOT, "agent_layer", "__init__.py")))

    def test_the_application_never_opens_the_agent_layer_s_own_folder(self):
        """The agent layer's data is its own (step 13): its folder of Galaxia's home, <home>/agent_layer/ -- its
        database, its files -- is known to the agent layer's store alone (own.py), which the application never imports; and
        no module of the application names it, nor its database, to reach it by a path of its own (its words: a
        docstring may say where it is) -- but the one adapter of the list's folders (step 19b, phase 4: STILL_OPENS),
        which reads and writes them where they are until step 21's home move takes them to the platform's database."""
        from galaxia.agents.store import own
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
                for node in ast.walk(tree):
                    if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs and (
                            node.value == own.FOLDER or own.DATABASE in node.value
                            or f"/{own.FOLDER}/" in node.value):
                        found.add((rel, node.value))
        self.assertEqual(found, set())
        for rel in STILL_OPENS:                          # the exception is still one (else: off the list)
            with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
                self.assertIn(f'"{own.FOLDER}"', fh.read(), rel)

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
        """Of galaxia's agents, the application imports AgentAPI (galaxia.agents.api) alone."""
        found = set()
        for package in APPLICATION:
            for path in _files(package):
                for module in _imported(path):
                    if (module == "galaxia.agents" or module.startswith("galaxia.agents.")) and not (
                            module == "galaxia.agents.api" or module.startswith("galaxia.agents.api.")) \
                            and not module.startswith("galaxia.agents.harnesses"):     # (the harness: listed below)
                        found.add((os.path.relpath(path, ROOT), module))
        self.assertOnly(found, APPLICATION_STILL_IMPORTS)

    def test_the_application_layer_imports_nothing_of_ag(self):
        """Every package of the application layer, walked to any depth: none imports ag or galaxia but core (galaxia.core:
        both layers reach it the same way) and AgentAPI, besides the known exceptions above. Its packages are found, not assumed,
        so a package added -- or one gone -- is seen."""
        top = os.path.join(ROOT, "application_layer")
        found = {name for name in os.listdir(top) if os.path.isdir(os.path.join(top, name)) and not _made(name)
                 and _holds_python(os.path.join(top, name))}
        self.assertEqual(found, APPLICATION_PACKAGES)
        def core_or_api(module):
            return any(module == p or module.startswith(p + ".") for p in ("galaxia.core", "galaxia.agents.api"))
        self.assertOnly(_crossings(APPLICATION, AG, allowed=core_or_api), APPLICATION_STILL_IMPORTS_AG)

    def test_core_imports_nothing_of_the_layers_above(self):
        """galaxia/core: nothing of application_layer, ag, nor galaxia's agents."""
        found = set()
        for path in _files(os.path.join("galaxia", "core")):
            for module in _imported(path):
                if _top(module) in GALAXIA + ("ag",) or module == "galaxia.agents" or module.startswith("galaxia.agents."):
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
        serves it (service.py), and no part of the agent layer imports it -- the model holds what they share."""
        found = set()
        for path in _files(os.path.join("galaxia", "agents")):
            rel = os.path.relpath(path, ROOT)
            if rel.startswith(os.path.join("galaxia", "agents", "api") + os.sep) or \
                    rel == os.path.join("galaxia", "agents", "service.py"):
                continue
            found |= {(rel, m) for m in _imported(path) if m == "galaxia.agents.api" or m.startswith("galaxia.agents.api.")}
        self.assertEqual(found, set())

    def test_the_supervisor_imports_nothing_of_galaxia(self):
        """galaxia/supervisor: the standard library alone -- it runs as a script, changing it ends every agent."""
        import sys
        stdlib = set(sys.stdlib_module_names)
        found = {(os.path.relpath(path, ROOT), module) for path in _files(os.path.join("galaxia", "supervisor"))
                 for module in _imported(path) if _top(module) not in stdlib}
        self.assertEqual(found, set())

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


if __name__ == "__main__":
    unittest.main()
