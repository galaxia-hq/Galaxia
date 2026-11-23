"""The layers' import rules (DESIGN.md, "Two layers"), checked on every module's imports, at any depth -- an import
inside a function counts as much as one at the top.

    ag, harness_kit       import nothing of Galaxia: agent_layer, ag_dashboard, app_kit, ag_apps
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
AGENT_LAYER = ("agent_layer",)
APPLICATION = ("ag_dashboard", "app_kit", "ag_apps")
GALAXIA = AGENT_LAYER + APPLICATION

# Imports still allowed, (the importing file, the package it imports), each with the stage that removes it.
AG_STILL_IMPORTS = {
    ("ag/cli/main.py", "ag_dashboard"),                 # `ag dashboard`: a plugin of the ag command (stage 8)
    ("ag/ag_harness/home/__init__.py", "app_kit"),      # apps' pollers: handed in as contributions (stage 8)
}
AGENT_LAYER_STILL_IMPORTS = {                           # agent_layer/api/local/ while code moves (stages 1-3)
    ("agent_layer/api/local/today.py", "ag_dashboard"),
}

# ag_dashboard's modules whose code is the agent layer's, until stage 3 moves it into agent_layer (data.py, chat_view.py,
# history.py and files.py are split there: their reads of ag's log and their status go, their views stay). Every
# other module of the application layer reaches them only through AgentAPI (stage 2).
AGENT_SIDE = {
    "sessions", "live", "data", "chat_view", "history", "files", "coordination", "coordinators", "groups",
    "group_admin", "placement", "folders", "gatherer_folders", "branches", "merges", "naming", "answers", "actions",
    "migrating", "work", "restart",
}
# (application file, agent-side module) still imported directly: each goes as its area moves onto AgentAPI (stage 2).
APPLICATION_STILL_REACHES = {
    ("ag_dashboard/server.py", m) for m in
    ("actions", "branches", "coordination", "data", "folders", "groups", "live", "migrating", "sessions")
} | {
    ("ag_dashboard/api/home.py", m) for m in
    ("folders", "gatherer_folders", "group_admin", "groups", "naming", "sessions")
} | {
    ("ag_dashboard/api/sessions.py", m) for m in ("coordination", "data", "groups", "sessions")
} | {
    ("ag_dashboard/app_host.py", "groups"), ("ag_dashboard/app_host.py", "sessions"),
    ("ag_dashboard/app_agents.py", "naming"), ("ag_dashboard/app_agents.py", "sessions"),
    ("ag_dashboard/saved.py", "data"), ("ag_dashboard/saved.py", "sessions"),
    ("ag_dashboard/__main__.py", "data"), ("ag_dashboard/__main__.py", "live"),
    ("ag_dashboard/api/stream.py", "chat_view"), ("ag_dashboard/api/stream.py", "data"),
    ("ag_dashboard/app_docs.py", "files"), ("ag_dashboard/tasks.py", "folders"), ("ag_dashboard/monitor.py", "files"),
    ("ag_dashboard/task_links.py", "sessions"), ("ag_dashboard/access.py", "sessions"),
    ("ag_dashboard/app_catalog.py", "data"), ("ag_dashboard/livedocs.py", "data"),
    ("ag_dashboard/settings.py", "sessions"), ("ag_dashboard/avatars.py", "sessions"),
    ("ag_dashboard/tool_gateway.py", "sessions"), ("ag_dashboard/app_schedules.py", "data"),
    ("ag_dashboard/api/files.py", "files"), ("ag_dashboard/api/branches.py", "branches"),
    ("ag_dashboard/api/common.py", "sessions"), ("ag_dashboard/api/agent.py", "data"),
    ("ag_dashboard/api/history.py", "history"),
}
# The Server's agent-side parts (server.py makes them and hands them to LocalAgentAPI): a route reaches agents through
# `srv.agent_api`, not through these. (route file, part) still used: each goes as its area moves onto AgentAPI.
SERVER_PARTS = {"sessions", "crew", "branches", "known", "hub", "calls"}
ROUTES_STILL_USE = {
    ("ag_dashboard/api/agent.py", "calls"), ("ag_dashboard/api/app_catalog.py", "sessions"),
    ("ag_dashboard/api/apps.py", "sessions"), ("ag_dashboard/api/branches.py", "branches"),
    ("ag_dashboard/api/branches.py", "hub"), ("ag_dashboard/api/home.py", "hub"),
    ("ag_dashboard/api/home.py", "sessions"), ("ag_dashboard/api/sessions.py", "branches"),
    ("ag_dashboard/api/sessions.py", "crew"), ("ag_dashboard/api/sessions.py", "hub"),
    ("ag_dashboard/api/sessions.py", "sessions"), ("ag_dashboard/api/stream.py", "calls"),
    ("ag_dashboard/api/stream.py", "hub"), ("ag_dashboard/api/stream.py", "sessions"),
    ("ag_dashboard/api/terminal.py", "sessions"),
}


def _files(package):
    top = os.path.join(ROOT, package)
    for folder, dirs, files in os.walk(top):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", "node_modules", "static", "vendor")]
        for name in files:
            if name.endswith(".py"):
                yield os.path.join(folder, name)


def _imported(path):
    """The absolute module names `path` imports, anywhere in it."""
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module
            for alias in node.names:                      # `from agent_layer import api` names agent_layer.api
                yield f"{node.module}.{alias.name}"


def _top(module):
    return module.split(".")[0]


def _crossings(packages, forbidden, allowed=lambda module: False):
    """{(file, the forbidden package it imports)} for every module of `packages`."""
    found = set()
    for package in packages:
        for path in _files(package):
            rel = os.path.relpath(path, ROOT)
            for module in _imported(path):
                if _top(module) in forbidden and not allowed(module):
                    found.add((rel, _top(module)))
    return found


class LayersTest(unittest.TestCase):
    def assertOnly(self, found, still_allowed):
        new = sorted(found - still_allowed)
        gone = sorted(still_allowed - found)
        self.assertFalse(new, f"imports across the layers: {new}")
        self.assertFalse(gone, f"no longer imported, so take them off the list: {gone}")

    def test_ag_imports_nothing_of_galaxia(self):
        self.assertOnly(_crossings(AG, GALAXIA), AG_STILL_IMPORTS)

    def test_agent_layer_imports_nothing_of_the_application_layer(self):
        self.assertOnly(_crossings(AGENT_LAYER, APPLICATION), AGENT_LAYER_STILL_IMPORTS)

    def test_the_application_layer_uses_only_agent_layer_api(self):
        def through_the_api(module):
            return module == "agent_layer" or module == "agent_layer.api" or module.startswith("agent_layer.api.")
        self.assertOnly(_crossings(APPLICATION, AGENT_LAYER, allowed=through_the_api), set())

    def test_the_application_layer_reaches_agents_only_through_agent_layer_api(self):
        found = set()
        for package in APPLICATION:
            for path in _files(package):
                rel = os.path.relpath(path, ROOT)
                if rel.startswith("ag_dashboard/") and rel.count("/") == 1 and \
                        os.path.splitext(os.path.basename(rel))[0] in AGENT_SIDE:
                    continue                                  # an agent-side module itself
                for module in _dashboard_modules(path):
                    if module in AGENT_SIDE:
                        found.add((rel, module))
        self.assertOnly(found, APPLICATION_STILL_REACHES)

    def test_routes_reach_agents_through_agent_api_not_the_servers_parts(self):
        found = set()
        for path in _files("ag_dashboard"):
            rel = os.path.relpath(path, ROOT)
            name = os.path.splitext(os.path.basename(rel))[0]
            if rel.count("/") == 1 and (name in AGENT_SIDE or name == "server"):
                continue
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr in SERVER_PARTS and \
                        isinstance(node.value, ast.Name) and node.value.id == "srv":
                    found.add((rel, node.attr))
        self.assertOnly(found, ROUTES_STILL_USE)


def _dashboard_modules(path):
    """The ag_dashboard modules (by their name in the package) the file imports, relative imports included."""
    rel = os.path.relpath(path, os.path.join(ROOT, "ag_dashboard"))
    depth = rel.count(os.sep)                          # 0: ag_dashboard/x.py, 1: ag_dashboard/api/x.py
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), path)
    inside = not rel.startswith("..")
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom):
            continue
        if node.level == 0 and node.module and node.module.split(".")[0] == "ag_dashboard":
            parts = node.module.split(".")[1:]
            yield from (parts[:1] if parts else [a.name for a in node.names])
        elif inside and node.level == depth + 1:       # relative to ag_dashboard itself
            yield from ([node.module.split(".")[0]] if node.module else [a.name for a in node.names])


if __name__ == "__main__":
    unittest.main()
