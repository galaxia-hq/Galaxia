"""The panel kit (application_layer/app_kit/js/galaxia.js) and galaxia_app's definition agree: the kit's list of calls
and handlers -- generated from the definition by frontend/compositor/scripts/gen-kit.mjs, between its "generated" lines -- is the
definition's, each call a panel makes (where "both" or "panel") with its parameters in order and whether a stream
answers it, and its TypeScript declarations (galaxia.d.ts) name each. A change of the definition fails here until
`pnpm gen:kit` is run (CI's `pnpm check:kit` compares every file it writes)."""

import json
import os
import re
import subprocess
import shutil
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "application_layer", "galaxia_app"))   # this checkout's library, not another's

from galaxia_app import definition  # noqa: E402

JS = os.path.join(ROOT, "application_layer", "app_kit", "js")
BEGIN, END = "// ---- generated from galaxia_app's definition", "// ---- end of what is generated"


def camel(s: str) -> str:
    return re.sub(r"_([a-z])", lambda m: m.group(1).upper(), s)


class PanelKitTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(JS, "galaxia.js"), encoding="utf-8") as fh:
            text = fh.read()
        self.block = text[text.index(BEGIN):text.index(END)]
        with open(os.path.join(JS, "galaxia.d.ts"), encoding="utf-8") as fh:
            self.dts = fh.read()

    def kit(self):
        """The kit's lists, as node reads them (its generated part is plain JavaScript)."""
        if not shutil.which("node"):
            self.skipTest("no node here")
        script = self.block + "\nconsole.log(JSON.stringify({ PROTOCOL, CALLS, HANDLERS, SYSTEM }));"
        return json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)

    def test_its_calls_are_the_definitions_a_panel_makes(self):
        got = self.kit()
        self.assertEqual(got["PROTOCOL"], "%d.%d" % definition.PROTOCOL)
        want = {c.name: [c.where, list(c.params), c.stream] for c in definition.CALLS.values()
                if c.where != definition.BACKEND}
        self.assertEqual(got["CALLS"], want)

    def test_the_system_tier_apart_and_declared_apart(self):
        """The system tier's calls (definition.SYSTEM): the kit's SYSTEM (`galaxia.system`), declared in
        galaxia-system.d.ts alone -- none of those of its own in galaxia.d.ts, which no first party app needs."""
        want = {c.name: [c.where, list(c.params), c.stream] for c in definition.SYSTEM.values()
                if c.where != definition.BACKEND}
        self.assertEqual(self.kit()["SYSTEM"], want)
        with open(os.path.join(JS, "galaxia-system.d.ts"), encoding="utf-8") as fh:
            system_dts = fh.read()
        parts = dict(re.findall(r"\n  readonly (\w+): \{\n(.*?)\n  \};", system_dts, re.S))
        public = dict(re.findall(r"\n  readonly (\w+): \{\n(.*?)\n  \};", self.dts, re.S))
        for c in definition.SYSTEM.values():
            part, what = c.name.split(".")
            with self.subTest(call=c.name):
                self.assertRegex(parts.get(part, ""), rf"(?m)^\s+{camel(what)}\(")
                if c.name not in definition.CALLS:
                    self.assertNotRegex(public.get(part, ""), rf"(?m)^\s+{camel(what)}\(")
        self.assertNotIn("system", public)

    def test_its_handlers_are_the_panels(self):
        got = self.kit()["HANDLERS"]
        want = {h.name: list(h.params) for h in definition.HANDLERS.values()
                if h.where in (definition.PANEL, definition.BOTH)}
        self.assertEqual({n: h[2] for n, h in got.items()}, want)

    def test_its_declarations_name_each(self):
        self.assertIn('export type GalaxiaProtocol = "%d.%d";' % definition.PROTOCOL, self.dts)
        parts = dict(re.findall(r"\n  readonly (\w+): \{\n(.*?)\n  \};", self.dts, re.S))
        for c in definition.CALLS.values():
            if c.where == definition.BACKEND:
                continue
            part, what = c.name.split(".")
            with self.subTest(call=c.name):
                self.assertRegex(parts.get(part, ""), rf"(?m)^\s+{camel(what)}\(", c.name)


if __name__ == "__main__":
    unittest.main()
