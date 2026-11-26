"""The layers' import rules (DESIGN.md, "Two layers"), checked on every module's imports, at any depth -- an import
inside a function counts as much as one at the top.

    ag, harness_kit       import nothing of Galaxia: agent_layer, home_kit, application_layer
    home_kit              imports nothing of either layer (agent_layer, application_layer): the agent layer's kit
                          for the home, which the application layer never imports (step 13a: its data its own, in
                          <home>/galaxia/; where the home is, AgentAPI's agent_layer.api.where); nor does it name the
                          agent layer's own folder there, <home>/galaxia/agent_layer/, nor its database (step 13)
    agent_layer           imports nothing of the application layer: application_layer
    the application layer imports of agent_layer only agent_layer.api, and of it never the tests' way to the agent
                          side behind it (agent_layer.api.local.testing), nor reaches its parts (`.parts`); and nothing
                          of ag or harness_kit, which lie beneath the agent layer -- in every one of its packages
                          (server, installer, interface, sdk, testing), at any depth
    the top level         holds no Python package of Galaxia's but ag, harness_kit, agent_layer, application_layer,
                          home_kit and tests: what is added goes into one of them (Galaxia comes with no app: each is
                          a repository of its own)

Each rule has a list of the imports still allowed while the code moves (DESIGN.md, "Plan"). An entry is a known
exception, not a permission: the test fails when a new one appears, and also when a listed one is gone, so the list is
kept to what is still true and only shrinks.
"""

import ast
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

AG = ("ag", "harness_kit")
HOME_KIT = ("home_kit",)
AGENT_LAYER = ("agent_layer",)
APPLICATION = ("application_layer",)                 # the server, the installer, galaxia_app's folder, the harness
# The application layer's packages: each folder of application_layer that holds Python.
APPLICATION_PACKAGES = {"server", "installer", "interface", "sdk", "testing"}
GALAXIA = AGENT_LAYER + HOME_KIT + APPLICATION

# Imports still allowed, (the importing file, the package it imports), each with the stage that removes it.
AG_STILL_IMPORTS = {
    ("ag/cli/main.py", "application_layer"),                  # `ag dashboard`: a plugin of the ag command (stage 8)
    ("ag/ag_harness/home/__init__.py", "application_layer"),  # the installer: apps' pollers, as contributions (stage 8)
}
# What the agent layer still imports of the application, (the importing file, the module it imports): none since stage
# 3. It reaches the application only through what it is given at build (contributions, the application's side:
# agent_layer/api/).
AGENT_LAYER_STILL_IMPORTS = set()
# What the application layer still imports of agent_layer besides its api, (the importing file, the module it imports).
APPLICATION_STILL_IMPORTS = set()
# What the application layer still imports of ag and harness_kit, (the importing file, the package it imports). None
# of these has a step of the plan that removes it yet.
APPLICATION_STILL_IMPORTS_AG = {
    # the harness builds a test's home with ag's own code -- its hooks' server, its adaptors, its paths and keys -- and
    # does `ag home insert` in the test's process (insert_here)
    ("application_layer/testing/home.py", "ag"),
    ("application_layer/testing/apps.py", "ag"),
    # harness_kit's DEFAULT harness and each harness's rules: an app's agent started (app_agents.py, api/apps.py,
    # apps/calls.py), the harnesses an app may start one on (apps/calls.py), the tools a harness takes
    # (tool_gateway.py), the edit guard's rules (app_guard.py)
    ("application_layer/server/app_agents.py", "harness_kit"),
    ("application_layer/server/api/apps.py", "harness_kit"),
    ("application_layer/server/apps/calls.py", "harness_kit"),
    ("application_layer/server/tool_gateway.py", "harness_kit"),
    ("application_layer/server/app_guard.py", "harness_kit"),
}
# The agent side's parts (agent_layer/api/local/parts.py): a route reaches agents through `srv.agent_api`, never
# these, which the Server no longer holds. (The hub, `srv.hub`, is the application's own: hub.py.)
SERVER_PARTS = {"sessions", "crew", "known", "calls", "listener", "fallback"}
ROUTES_STILL_USE = set()
# The Python packages at the top level: the two layers, the agent layer's kit for the home, ag (until stage 8) and the
# tests.
TOP_LEVEL = {"ag", "harness_kit", "agent_layer", "application_layer", "home_kit", "tests"}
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

    def test_home_kit_imports_nothing_of_either_layer(self):
        self.assertOnly(_crossings(HOME_KIT, AGENT_LAYER + APPLICATION), set())

    def test_agent_layer_imports_nothing_of_the_application_layer(self):
        self.assertOnly(_crossings(AGENT_LAYER, APPLICATION, precise=True), AGENT_LAYER_STILL_IMPORTS)

    def test_the_application_layer_imports_nothing_of_home_kit(self):
        """The application keeps its own data (application_layer/server/galaxia_home.py, store.py), and asks the agent
        layer where the home is: home_kit is the agent layer's, at any depth of any of the application's packages."""
        self.assertOnly(_crossings(APPLICATION, HOME_KIT, precise=True), set())

    def test_the_application_never_opens_the_agent_layer_s_own_folder(self):
        """The agent layer's data is its own (step 13): its folder of the home, <home>/galaxia/agent_layer/ -- its
        database, its files -- is known to home_kit alone (own.py), which the application never imports (above); and
        no module of the application names it, nor its database, to reach it by a path of its own (its words: a
        docstring may say where it is)."""
        from home_kit import own
        found = set()
        for package in APPLICATION:
            for path in _files(package):
                rel = os.path.relpath(path, ROOT)
                with open(path, encoding="utf-8") as fh:
                    tree = ast.parse(fh.read(), path)
                docs = {id(n.body[0].value) for n in ast.walk(tree)
                        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body
                        and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
                for node in ast.walk(tree):
                    if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs and (
                            node.value == own.FOLDER or own.DATABASE in node.value
                            or f"{own.GALAXIA}/{own.FOLDER}" in node.value):
                        found.add((rel, node.value))
        self.assertEqual(found, set())

    def test_the_application_layer_uses_only_agent_layer_api(self):
        def through_the_api(module):
            return module == "agent_layer" or module == "agent_layer.api" or module.startswith("agent_layer.api.")
        self.assertOnly(_crossings(APPLICATION, AGENT_LAYER, allowed=through_the_api, precise=True),
                        APPLICATION_STILL_IMPORTS)

    def test_the_application_layer_imports_nothing_of_ag(self):
        """Every package of the application layer, walked to any depth: none imports ag or harness_kit (but the known
        exceptions above). Its packages are found, not assumed, so a package added -- or one gone -- is seen."""
        top = os.path.join(ROOT, "application_layer")
        found = {name for name in os.listdir(top) if os.path.isdir(os.path.join(top, name)) and not _made(name)
                 and _holds_python(os.path.join(top, name))}
        self.assertEqual(found, APPLICATION_PACKAGES)
        self.assertOnly(_crossings(APPLICATION, AG), APPLICATION_STILL_IMPORTS_AG)     # (application_layer whole)

    def test_the_daemon_is_the_agent_layer_s_and_its_client_agentapi_s(self):
        """The agent layer's daemon (agent_layer/daemon.py) is agent layer: the application starts it as a process, and
        reaches it through agent_layer.api's client (client.py), which imports neither the daemon nor the
        application."""
        daemon = os.path.join(ROOT, "agent_layer", "daemon.py")
        self.assertEqual({m for m in _imported(daemon) if _top(m) in APPLICATION}, set())
        client = os.path.join(ROOT, "agent_layer", "api", "client.py")
        self.assertEqual({m for m in _imported(client) if _top(m) in APPLICATION or m.startswith("agent_layer.daemon")},
                         set())
        found = {(os.path.relpath(path, ROOT), module) for package in APPLICATION for path in _files(package)
                 for module in _imported(path) if module.startswith("agent_layer.daemon")}
        self.assertEqual(found, set())

    def test_the_application_never_reaches_the_agent_side_behind_agent_api(self):
        found = set()
        for package in APPLICATION:
            for path in _files(package):
                rel = os.path.relpath(path, ROOT)
                with open(path, encoding="utf-8") as fh:
                    tree = ast.parse(fh.read(), path)
                found |= {(rel, "agent_layer.api.local.testing") for module in _imported(path)
                          if module.startswith("agent_layer.api.local.testing")}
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
