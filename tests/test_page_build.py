# Dies with the Python server: its own internals (tests/platform_conformance/sorted.py; DESIGN.md, "Step 15", 6.2).
"""application_layer/server/page_build.py: the Python platform's way to the page's build, build.mjs at the repository's
root (whose own rules -- how pnpm is found, the steps and what a failed one tells, --ensure, --check -- are
build.test.mjs's): when the page -- and a shipped app's panel or backend -- counts as built, which it says as the
platform starts without asking a process, by the same rules as build.mjs's (SameRulesTest, where a Node is on PATH);
the build asked of the script, and what it tells passed on; and that it needs nothing but the standard library (setup.py
loads it before anything is installed). Node is a stand-in on a PATH of the test's own, but in SameRulesTest."""

import ast
import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from application_layer.server import page_build  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL_NODE = shutil.which("node")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = self.tmp.name
        self.root = os.path.join(root, "repo")             # the repository: the front end's workspace at its root
        self.static = os.path.join(self.root, "application_layer", "server", "static")
        self.index = os.path.join(self.static, "index.html")
        self.kit = os.path.join(self.root, "application_layer", "server", "panel_kit")
        self.kit_index = os.path.join(self.kit, "galaxia.js")
        self.bin = os.path.join(root, "bin")
        self.fakes = os.path.join(root, "fakes")
        self.log = os.path.join(root, "log")
        for d in (os.path.join(self.root, "frontend", "compositor", "src"), self.bin, self.fakes):
            os.makedirs(d)
        self.write(os.path.join(self.root, "package.json"), json.dumps({"packageManager": "pnpm@12.16.1+sha512.ab"}))
        self.write(os.path.join(self.root, "pnpm-workspace.yaml"), "packages:\n  - frontend/compositor\n")
        self.write(os.path.join(self.root, "frontend", "compositor", "src", "main.ts"), "")
        self.write(os.path.join(self.root, "build.mjs"), "")
        for name, value in (("ROOT", self.root), ("STATIC", self.static), ("INDEX", self.index), ("KIT", self.kit),
                            ("KIT_INDEX", self.kit_index)):
            patch = mock.patch.object(page_build, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        env = mock.patch.dict(os.environ, {"PATH": self.bin})
        env.start()
        self.addCleanup(env.stop)

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def built_at(self, when, kit=True):
        self.write(self.index, "<!doctype html>")
        os.utime(self.index, (when, when))
        if kit:
            self.write(self.kit_index, "(function () {})();")
            os.utime(self.kit_index, (when, when))

    def node(self, body=""):
        """A stand-in for Node on the test's PATH: each run logged (its arguments), then `body` (Python, with `args` its
        arguments)."""
        fake = os.path.join(self.fakes, "node.py")
        self.write(fake, f"import os, sys, json\nargs = sys.argv[1:]\nwith open({self.log!r}, 'a') as fh:\n"
                         "    print(json.dumps(args), file=fh)\n" + body + "\n")
        if os.name == "nt":
            self.write(os.path.join(self.bin, "node.cmd"), f'@"{sys.executable}" "{fake}" %*\n')
            return
        path = os.path.join(self.bin, "node")
        self.write(path, f'#!/bin/sh\nexec "{sys.executable}" "{fake}" "$@"\n')
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

    def ran(self):
        with open(self.log, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh]


class WrongTest(Base):
    def test_not_built(self):
        self.assertEqual(page_build.wrong(), "the platform's page is not built")

    def test_the_panel_kit_not_built(self):
        self.built_at(time.time() + 60, kit=False)
        self.assertEqual(page_build.wrong(), "the platform's panel kit is not built")

    def test_built_after_its_source_is_right(self):
        self.built_at(time.time() + 60)
        self.assertIsNone(page_build.wrong())

    def test_a_source_changed_since_the_build(self):
        self.built_at(time.time() - 60)
        self.assertEqual(page_build.wrong(), "the platform's page is older than its source in frontend/ or apps/")

    def test_a_lockfile_changed_since_the_build(self):
        self.built_at(time.time() + 60)
        lock = os.path.join(self.root, "pnpm-lock.yaml")
        self.write(lock, "")
        os.utime(lock, (time.time() + 120, time.time() + 120))
        self.assertIn("older than its source", page_build.wrong())

    def test_a_package_it_is_built_on_changed_since_the_build(self):
        self.built_at(time.time() + 60)
        source = os.path.join(self.root, "frontend", "packages", "ui", "src", "format.ts")
        self.write(source, "")
        os.utime(source, (time.time() + 120, time.time() + 120))
        self.assertIn("older than its source", page_build.wrong())

    def test_what_a_package_installs_is_not_its_source(self):
        self.built_at(time.time() + 60)
        installed = os.path.join(self.root, "frontend", "packages", "ui", "node_modules", "x", "index.js")
        self.write(installed, "")
        os.utime(installed, (time.time() + 120, time.time() + 120))
        self.assertIsNone(page_build.wrong())

    def test_a_shipped_app_s_backend_built_with_it(self):
        """apps/<name>/backend/, a package: its dist/backend.mjs (what its manifest's command runs) is part of the
        build -- missing, or older than its source (apps/, or the SDK it bundles: frontend/packages), it is wrong."""
        self.write(os.path.join(self.root, "apps", "README.md"), "")
        self.write(os.path.join(self.root, "apps", "plain", "app.toml"), 'name = "plain"\n')   # no backend of its own
        self.write(os.path.join(self.root, "apps", "chat", "backend", "package.json"), "{}")
        self.write(os.path.join(self.root, "apps", "chat", "backend", "src", "main.ts"), "")
        out = os.path.join(self.root, "apps", "chat", "backend", "dist", "backend.mjs")
        self.assertEqual(page_build.backends(), [out])
        self.built_at(time.time() + 60)
        self.assertEqual(page_build.wrong(), "a shipped app's backend, apps/chat/backend/, is not built")
        self.write(out, "")
        os.utime(out, (time.time() + 60, time.time() + 60))
        self.assertIsNone(page_build.wrong())                 # its own build is not its source
        os.utime(out, (time.time() - 60, time.time() - 60))
        self.assertIn("older than its source in frontend/ or apps/", page_build.wrong())
        os.utime(out, (time.time() + 60, time.time() + 60))
        sdk = os.path.join(self.root, "frontend", "packages", "app", "src", "index.ts")
        self.write(sdk, "")
        os.utime(sdk, (time.time() + 120, time.time() + 120))
        self.assertIn("older than its source", page_build.wrong())
        os.remove(os.path.join(self.root, "pnpm-workspace.yaml"))   # outside a checkout: shipped built, none built here
        self.assertEqual(page_build.backends(), [])

    def test_a_shipped_app_s_panel_built_with_it(self):
        """apps/<name>/panel/, a package: its dist/index.html (the page its manifest's [panel] entry names: Chat's, every
        agent's pane; Settings') is part of the build -- missing, or older than its source, it is wrong."""
        panel = os.path.join(self.root, "apps", "settings", "panel")
        self.write(os.path.join(panel, "package.json"), "{}")
        self.write(os.path.join(panel, "src", "main.tsx"), "")
        built = os.path.join(panel, "dist", "index.html")
        self.assertEqual(page_build.panels(), [built])
        self.built_at(time.time() + 60)
        self.assertEqual(page_build.wrong(), "a shipped app's panel, apps/settings/panel/, is not built")
        self.write(built, "<!doctype html>")
        os.utime(built, (time.time() + 60, time.time() + 60))
        self.assertIsNone(page_build.wrong())                 # its own build is not its source
        source = os.path.join(panel, "src", "main.tsx")
        os.utime(source, (time.time() + 120, time.time() + 120))
        self.assertIn("older than its source in frontend/ or apps/", page_build.wrong())
        os.remove(os.path.join(self.root, "pnpm-workspace.yaml"))   # outside a checkout: shipped built, none built here
        self.assertEqual(page_build.panels(), [])

    def test_a_panel_built_for_a_snapshot_too(self):
        """A panel whose package builds it for a snapshot too (its `build`: `--mode snapshot`, the Sidebar's): its
        dist/snapshot/snapshot.html, the panel a snapshot carries, is part of the build -- missing, it is wrong."""
        panel = os.path.join(self.root, "apps", "sidebar", "panel")
        self.write(os.path.join(panel, "package.json"),
                   '{"scripts": {"build": "vite build && vite build --mode snapshot"}}')
        self.write(os.path.join(panel, "src", "main.tsx"), "")
        built = os.path.join(panel, "dist", "index.html")
        snapshot = os.path.join(panel, "dist", "snapshot", "snapshot.html")
        self.assertEqual(page_build.panels(), [built, snapshot])
        self.built_at(time.time() + 60)
        self.write(built, "<!doctype html>")
        os.utime(built, (time.time() + 60, time.time() + 60))
        self.assertEqual(page_build.wrong(), "a shipped app's panel, apps/sidebar/panel/, is not built")
        self.write(snapshot, "<!doctype html>")
        os.utime(snapshot, (time.time() + 60, time.time() + 60))
        self.assertIsNone(page_build.wrong())

    def test_outside_a_checkout_a_build_is_right(self):
        self.built_at(time.time() - 60)
        os.remove(os.path.join(self.root, "pnpm-workspace.yaml"))
        self.assertFalse(page_build.checkout())
        self.assertIsNone(page_build.wrong())


@unittest.skipUnless(REAL_NODE, "no Node on PATH")
class SameRulesTest(Base):
    """What counts as built is build.mjs's rule, kept here too (a platform's start asks no process): the two the same --
    the sources, and what each says of a checkout in each state (build.mjs --check)."""

    def check(self):
        out = subprocess.run([REAL_NODE, os.path.join(self.root, "build.mjs"), "--check"], capture_output=True,
                             text=True, check=True)
        return out.stdout.strip() or None

    def test_the_same_sources(self):
        got = subprocess.run([REAL_NODE, "--input-type=module", "-e",
                              f"import * as b from {json.dumps(os.path.join(REPO, 'build.mjs'))};"
                              "console.log(JSON.stringify([b.SOURCES, b.NOT_SOURCES, b.APPS, b.COMMAND]))"],
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(got), [list(page_build.SOURCES), list(page_build.NOT_SOURCES), page_build.APPS,
                                           page_build.COMMAND])

    def test_the_same_answers(self):
        shutil.copy(os.path.join(REPO, "build.mjs"), os.path.join(self.root, "build.mjs"))
        panel = os.path.join(self.root, "apps", "sidebar", "panel")
        backend = os.path.join(self.root, "apps", "chat", "backend")
        self.write(os.path.join(panel, "package.json"), '{"scripts": {"build": "vite build --mode snapshot"}}')
        self.write(os.path.join(backend, "package.json"), "{}")
        states = []

        def state():
            states.append(page_build.wrong())
            self.assertEqual(page_build.wrong(), self.check(), len(states))

        state()                                                          # not built
        self.built_at(time.time() + 60, kit=False)
        state()                                                          # no kit
        self.built_at(time.time() + 60)
        state()                                                          # no panel
        for out in (os.path.join(panel, "dist", "index.html"), os.path.join(panel, "dist", "snapshot", "snapshot.html")):
            self.write(out, "")
            os.utime(out, (time.time() + 60, time.time() + 60))
            state()                                                      # no snapshot; no backend
        out = os.path.join(backend, "dist", "backend.mjs")
        self.write(out, "")
        os.utime(out, (time.time() + 60, time.time() + 60))
        state()                                                          # no TypeScript platform (none asked)
        self.write(os.path.join(self.root, "galaxia", "platform", "package.json"), "{}")
        state()                                                          # its package: not built
        bundle = os.path.join(self.root, "galaxia", "platform", "dist", "platform.mjs")
        self.write(bundle, "")
        os.utime(bundle, (time.time() + 60, time.time() + 60))
        state()                                                          # built
        installed = os.path.join(self.root, "frontend", "packages", "ui", "node_modules", "x.js")
        self.write(installed, "")
        os.utime(installed, (time.time() + 120, time.time() + 120))
        state()                                                          # what a package installs: not a source
        os.utime(out, (time.time() - 60, time.time() - 60))
        state()                                                          # older than its source
        os.remove(os.path.join(self.root, "pnpm-workspace.yaml"))
        state()                                                          # outside a checkout
        self.assertEqual(len(set(states)), 7, states)


class BuildTest(Base):
    def test_built_by_the_script(self):
        self.node("")
        page_build.build(quiet=True)
        self.assertEqual(self.ran(), [[os.path.join(self.root, "build.mjs"), "--quiet"]])

    def test_a_failure_told_with_its_output(self):
        self.node('print("step output", file=sys.stderr)\n'
                  'print("error: `corepack pnpm install` in /r failed (exit 3):\\nERR_PNPM", file=sys.stderr)\n'
                  'sys.exit(1)')
        err = io.StringIO()
        with self.assertRaises(page_build.BuildError) as got, contextlib.redirect_stderr(err):
            page_build.build()
        self.assertNotIsInstance(got.exception, page_build.NoTools)
        self.assertEqual(str(got.exception), "`corepack pnpm install` in /r failed (exit 3):\nERR_PNPM")
        self.assertIn("step output", err.getvalue())         # not quiet: the steps' output shown

    def test_no_tools(self):
        self.node('print("error: building the platform\'s page needs pnpm", file=sys.stderr)\nsys.exit(2)')
        with self.assertRaises(page_build.NoTools) as got:
            page_build.build(quiet=True)
        self.assertEqual(str(got.exception), "building the platform's page needs pnpm")

    def test_no_node(self):
        with self.assertRaises(page_build.NoTools) as got:
            page_build.build()
        self.assertIn("Node.js 22.12", str(got.exception))
        self.assertIn("Galaxia wheel", str(got.exception))

    def test_by_hand_the_script_run(self):
        self.node('print("the platform\'s page is built and up to date")\nsys.exit(0)')
        self.assertEqual(page_build.main(["--if-needed"]), 0)
        self.assertEqual(self.ran(), [[os.path.join(self.root, "build.mjs"), "--if-needed"]])


class EnsureTest(Base):
    def builds(self):
        return (f'for out in ({self.index!r}, {self.kit_index!r}):\n'
                f'    os.makedirs(os.path.dirname(out), exist_ok=True)\n'
                f'    with open(out, "w") as fh:\n        fh.write("built")')

    def test_ensure_builds_what_is_out_of_date(self):
        self.node(self.builds())
        said = []
        page_build.ensure(said.append)
        self.assertEqual(said, ["the platform's page is not built: building it (the first time: the front end's "
                                "packages are installed first)"])
        self.assertEqual(self.ran(), [[os.path.join(self.root, "build.mjs")]])   # the first time: its steps shown
        self.assertIsNone(page_build.wrong())
        page_build.ensure(said.append)                     # up to date: nothing done, nothing said
        self.assertEqual(len(said), 1)
        self.assertEqual(len(self.ran()), 1)

    def test_ensure_tells_a_failed_build(self):
        self.node('print("error: `pnpm install` failed (exit 1):\\nboom", file=sys.stderr)\nsys.exit(1)')
        self.built_at(time.time() - 60)                    # built again (after a pull): quiet, its output told
        said = []
        page_build.ensure(said.append)
        self.assertEqual(said[0], "the platform's page is older than its source in frontend/ or apps/: building it")
        self.assertIn("boom", said[1])
        self.assertEqual(self.ran(), [[os.path.join(self.root, "build.mjs"), "--quiet"]])

    def test_ensure_with_no_node(self):
        said = []
        page_build.ensure(said.append)
        self.assertEqual(said[0], "the platform's page is not built: building it (the first time: the front end's "
                                  "packages are installed first)")
        self.assertIn("needs Node.js 22.12 or newer", said[1])

    def test_ensure_leaves_a_package_without_its_source(self):
        os.remove(os.path.join(self.root, "pnpm-workspace.yaml"))
        said = []
        page_build.ensure(said.append)
        self.assertEqual(said, [])


class StandaloneTest(unittest.TestCase):
    def test_it_imports_the_standard_library_alone(self):
        with open(page_build.__file__, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0, "a relative import: setup.py loads page_build.py alone")
                names = [node.module]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            else:
                continue
            for name in names:
                self.assertIn(name.split(".")[0], sys.stdlib_module_names, name)


if __name__ == "__main__":
    unittest.main()
