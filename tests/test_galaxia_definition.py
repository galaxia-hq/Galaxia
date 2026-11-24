"""The `galaxia` object's definition (application_layer/galaxia_app/galaxia_app/definition.py): well formed, its schema
JSON, and every capability it names one the manifest knows."""

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "application_layer", "galaxia_app"))   # this checkout's library, not another's
sys.path.insert(0, ROOT)

from galaxia_app import definition  # noqa: E402
from application_layer.app_kit import manifest  # noqa: E402


class DefinitionTest(unittest.TestCase):
    def test_well_formed_and_its_schema_json(self):
        definition.check()
        got = json.loads(json.dumps(definition.schema()))
        self.assertEqual(got["protocol"], "%d.%d" % definition.PROTOCOL)
        self.assertIn("agents.send", got["calls"])
        self.assertEqual(got["calls"]["agents.send"]["params"]["required"], ["channel", "text"])

    def test_every_capability_named_is_one_an_app_can_ask(self):
        named = {c.capability for c in definition.CALLS.values() if c.capability}
        self.assertLessEqual(named, set(manifest.CAPABILITIES) | {"notify", "docs", "actors"})

    def test_the_ui_is_the_panels_alone(self):
        for call in definition.CALLS.values():
            self.assertEqual(call.name.startswith("ui."), call.where == definition.PANEL, call.name)


if __name__ == "__main__":
    unittest.main()
