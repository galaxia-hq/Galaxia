"""The layers' import rules (DESIGN.md, "Two layers"), checked on every module's imports, at any depth -- an import
inside a function counts as much as one at the top.

    ag, harness_kit       import nothing of Galaxia: agent_layer, home_kit, ag_dashboard, app_kit, ag_apps
    home_kit              imports nothing of either layer (agent_layer, ag_dashboard, app_kit, ag_apps): both import it
    agent_layer           imports nothing of the application layer: ag_dashboard, app_kit, ag_apps
    the application layer imports of agent_layer only agent_layer.api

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
# What the agent layer still imports of the application, (the importing file, the module it imports): what the modules
# stage 3 moved out of ag_dashboard imported there, kept as it was. Stage 3's untangling takes them off, each crossing
# turned around (DESIGN.md, "Plan").
AGENT_LAYER_STILL_IMPORTS = {
    # the home's assembly: data.home folds in the application's records of each agent, and its apps' notices
    ("agent_layer/log/data.py", "ag_dashboard.avatars"),
    ("agent_layer/log/data.py", "ag_dashboard.hiding"),
    ("agent_layer/log/data.py", "ag_dashboard.saved"),
    ("agent_layer/log/data.py", "ag_dashboard.seen"),
    ("agent_layer/log/data.py", "ag_dashboard.tasks"),
    ("agent_layer/log/data.py", "ag_dashboard.titles"),
    ("agent_layer/log/data.py", "app_kit"),
    # what agents are launched with: the gateway's tools, an app agent's role
    ("agent_layer/runtime/sessions.py", "ag_dashboard.app_agents"),
    ("agent_layer/runtime/sessions.py", "ag_dashboard.mcp"),
    ("agent_layer/runtime/sessions.py", "ag_dashboard.tool_gateway"),
    # an agent's branch merged into the live documents the Editor shows
    ("agent_layer/runtime/branches.py", "ag_dashboard.livedocs"),
    # coordination and groups: the application's side of a group (titles, saved, tasks, app agents, access)
    ("agent_layer/coordination/coordination.py", "ag_dashboard.access"),
    ("agent_layer/coordination/coordination.py", "ag_dashboard.app_agents"),
    ("agent_layer/coordination/coordination.py", "ag_dashboard.saved"),
    ("agent_layer/coordination/coordination.py", "ag_dashboard.tasks"),
    ("agent_layer/coordination/coordination.py", "ag_dashboard.tool_gateway"),
    ("agent_layer/coordination/coordination.py", "app_kit"),
    ("agent_layer/coordination/coordinators.py", "ag_dashboard.titles"),
    ("agent_layer/coordination/folders.py", "ag_dashboard.saved"),
    ("agent_layer/coordination/group_admin.py", "ag_dashboard.titles"),
    ("agent_layer/coordination/groups.py", "ag_dashboard.app_agents"),
    ("agent_layer/coordination/groups.py", "ag_dashboard.task_links"),
    ("agent_layer/coordination/groups.py", "ag_dashboard.tasks"),
    ("agent_layer/coordination/groups.py", "ag_dashboard.titles"),
    ("agent_layer/coordination/groups.py", "ag_dashboard.tool_gateway"),
    ("agent_layer/coordination/groups.py", "app_kit"),
    # ag's config.toml, read and written as the dashboard's settings.py does (stage 1's LocalAgentAPI)
    ("agent_layer/api/local/settings.py", "ag_dashboard.settings"),
}
# What the application layer still imports of agent_layer besides its api, (the importing file, the module it imports):
# `ag dashboard restart`'s environment, an agent's (sessions.agent_env) less what ties it to one. Stage 3's untangling.
APPLICATION_STILL_IMPORTS = {
    ("ag_dashboard/restart.py", "agent_layer.runtime.sessions"),
}
# The Server's agent-side parts (server.py makes them and hands them to LocalAgentAPI): a route reaches agents through
# `srv.agent_api`, not through these. (route file, part) still used: each goes as its area moves onto AgentAPI.
SERVER_PARTS = {"sessions", "crew", "branches", "known", "hub", "calls"}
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
