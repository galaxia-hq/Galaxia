"""The layers' import rules (DESIGN.md, "Two layers"), checked on every module's imports, at any depth -- an import
inside a function counts as much as one at the top.

    ag, harness_kit       import nothing of Galaxia: agent_layer, home_kit, ag_dashboard, app_kit, ag_apps
    home_kit              imports nothing of either layer (agent_layer, ag_dashboard, app_kit, ag_apps): both import it
    agent_layer           imports nothing of the application layer: ag_dashboard, app_kit, ag_apps
    the application layer imports of agent_layer only agent_layer.api, and of it never the tests' way to the agent
                          side behind it (agent_layer.api.local.testing), nor reaches its parts (`.parts`)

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
APPLICATION = ("ag_dashboard", "app_kit", "ag_apps")
GALAXIA = AGENT_LAYER + HOME_KIT + APPLICATION

# Imports still allowed, (the importing file, the package it imports), each with the stage that removes it.
AG_STILL_IMPORTS = {
    ("ag/cli/main.py", "ag_dashboard"),                 # `ag dashboard`: a plugin of the ag command (stage 8)
    ("ag/ag_harness/home/__init__.py", "app_kit"),      # apps' pollers: handed in as contributions (stage 8)
}
# What the agent layer still imports of the application, (the importing file, the module it imports): none since stage
# 3. It reaches the application only through what it is given at build (contributions, documents, the application's
# side: agent_layer/api/).
AGENT_LAYER_STILL_IMPORTS = set()
# What the application layer still imports of agent_layer besides its api, (the importing file, the module it imports).
APPLICATION_STILL_IMPORTS = set()
# The agent side's parts (agent_layer/api/local/parts.py): a route reaches agents through `srv.agent_api`, never
# these, which the Server no longer holds. (The hub, `srv.hub`, is the application's own: hub.py.)
SERVER_PARTS = {"sessions", "crew", "branches", "known", "calls", "listener", "fallback"}
ROUTES_STILL_USE = set()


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
    """The absolute modules `path` imports, anywhere in it: `from ag_dashboard import tasks` imports ag_dashboard.tasks,
    `from app_kit import AppError` app_kit."""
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

    def test_ag_imports_nothing_of_galaxia(self):
        self.assertOnly(_crossings(AG, GALAXIA), AG_STILL_IMPORTS)

    def test_home_kit_imports_nothing_of_either_layer(self):
        self.assertOnly(_crossings(HOME_KIT, AGENT_LAYER + APPLICATION), set())

    def test_agent_layer_imports_nothing_of_the_application_layer(self):
        self.assertOnly(_crossings(AGENT_LAYER, APPLICATION, precise=True), AGENT_LAYER_STILL_IMPORTS)

    def test_the_application_layer_uses_only_agent_layer_api(self):
        def through_the_api(module):
            return module == "agent_layer" or module == "agent_layer.api" or module.startswith("agent_layer.api.")
        self.assertOnly(_crossings(APPLICATION, AGENT_LAYER, allowed=through_the_api, precise=True),
                        APPLICATION_STILL_IMPORTS)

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
        for path in _files("ag_dashboard"):
            rel = os.path.relpath(path, ROOT)
            if rel == os.path.join("ag_dashboard", "server.py"):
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
