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
AGENT_LAYER_STILL_IMPORTS = set()                       # agent_layer/api/local.py while code moves (stages 1-3)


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


if __name__ == "__main__":
    unittest.main()
