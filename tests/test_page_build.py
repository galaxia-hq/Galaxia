"""application_layer/server/page_build.py: when the dashboard's page -- and a shipped app's backend (apps/<name>/backend)
-- counts as built, how pnpm is found, the build's two steps and what a failed one tells, and that it needs nothing but
the standard library (setup.py loads it before anything is installed). Node, corepack, pnpm and npx are stand-ins on a
PATH of the test's own."""

import ast
import contextlib
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from application_layer.server import page_build  # noqa: E402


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
        for d in (os.path.join(self.root, "frontend", "compositor", "src"), self.bin, self.fakes):
            os.makedirs(d)
        self.write(os.path.join(self.root, "package.json"), json.dumps({"packageManager": "pnpm@12.16.1+sha512.ab"}))
        self.write(os.path.join(self.root, "pnpm-workspace.yaml"), "packages:\n  - frontend/compositor\n")
        self.write(os.path.join(self.root, "frontend", "compositor", "src", "main.ts"), "")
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

    def tool(self, name, body=""):
        """A stand-in for a program, on the test's PATH. `body` is Python, with `args` its arguments, the same on every
        OS; what starts it is the OS's own: a .cmd on Windows, a shell script elsewhere."""
        fake = os.path.join(self.fakes, name + ".py")
        self.write(fake, "import os, sys\nargs = sys.argv[1:]\n" + body + "\n")
        if os.name == "nt":
            self.write(os.path.join(self.bin, name + ".cmd"), f'@"{sys.executable}" "{fake}" %*\n')
            return
        path = os.path.join(self.bin, name)
        self.write(path, f'#!/bin/sh\nexec "{sys.executable}" "{fake}" "$@"\n')
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

    def built_at(self, when, kit=True):
        self.write(self.index, "<!doctype html>")
        os.utime(self.index, (when, when))
        if kit:
            self.write(self.kit_index, "(function () {})();")
            os.utime(self.kit_index, (when, when))


class WrongTest(Base):
    def test_not_built(self):
        self.assertEqual(page_build.wrong(), "the dashboard's page is not built")

    def test_the_panel_kit_not_built(self):
        self.built_at(time.time() + 60, kit=False)
        self.assertEqual(page_build.wrong(), "the dashboard's panel kit is not built")

    def test_built_after_its_source_is_right(self):
        self.built_at(time.time() + 60)
        self.assertIsNone(page_build.wrong())

    def test_a_source_changed_since_the_build(self):
        self.built_at(time.time() - 60)
        self.assertEqual(page_build.wrong(), "the dashboard's page is older than its source in frontend/ or apps/")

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
        agent's pane; Settings') is part of the build -- missing, or older than its source, it is wrong; built with the
        page (STEPS: every package of apps/)."""
        panel = os.path.join(self.root, "apps", "settings", "panel")
        self.write(os.path.join(panel, "package.json"), "{}")
        self.write(os.path.join(panel, "src", "main.tsx"), "")
        built = os.path.join(panel, "dist", "index.html")
        self.assertEqual(page_build.panels(), [built])
        self.assertIn("./apps/**", page_build.STEPS[1])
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


class PnpmTest(Base):
    def test_no_node(self):
        with self.assertRaises(page_build.BuildError) as got:
            page_build.pnpm()
        self.assertIn("Node.js 22.12", str(got.exception))
        self.assertIn("pip install actor-gatherer", str(got.exception))

    def test_a_node_too_old(self):
        for version in ("v18.20.0", "v20.18.3", "v21.7.0", "v22.11.0"):
            self.tool("node", f"print({version!r})")
            self.tool("corepack")
            with self.assertRaises(page_build.BuildError, msg=version) as got:
                page_build.pnpm()
            self.assertIn(version, str(got.exception))

    def test_corepack_first(self):
        self.tool("node", 'print("v22.12.0")')
        for name in ("corepack", "pnpm", "npx"):
            self.tool(name)
        self.assertEqual(page_build.pnpm(), [shutil.which("corepack"), "pnpm"])

    def test_a_pnpm_of_ones_own(self):
        self.tool("node", 'print("v20.19.1")')
        for name in ("pnpm", "npx"):
            self.tool(name)
        self.assertEqual(page_build.pnpm(), [shutil.which("pnpm")])

    def test_npx_fetches_the_version_named(self):
        self.tool("node", 'print("v25.1.0")')                  # Node 25 comes without corepack
        self.tool("npx")
        self.assertEqual(page_build.pnpm(), [shutil.which("npx"), "--yes", "pnpm@12.16.1"])

    def test_node_alone(self):
        self.tool("node", 'print("v22.12.0")')
        with self.assertRaises(page_build.BuildError) as got:
            page_build.pnpm()
        self.assertIn("corepack, pnpm or npx", str(got.exception))


class BuildTest(Base):
    def setUp(self):
        super().setUp()
        self.tool("node", 'print("v22.12.0")')
        self.log = os.path.join(self.tmp.name, "log")

    def corepack(self, then=""):
        self.tool("corepack", f'with open({self.log!r}, "a") as fh:\n'
                              '    print(os.getcwd(), " ".join(args + [os.environ["COREPACK_ENABLE_DOWNLOAD_PROMPT"]]), '
                              'sep="\\t", file=fh)\n' + then)

    def builds(self):
        return (f'if args[-1] == "build":\n'
                f'    for out in ({self.index!r}, {self.kit_index!r}):\n'
                f'        os.makedirs(os.path.dirname(out), exist_ok=True)\n'
                f'        with open(out, "w") as fh:\n            fh.write("built")')

    def test_installed_then_built(self):
        self.corepack(self.builds())
        page_build.build(quiet=True)
        with open(self.log, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        self.assertEqual([line.split("\t")[1] for line in lines],
                         ["pnpm install --frozen-lockfile --ignore-scripts 0",
                          "pnpm --filter @galaxia/kit --filter @galaxia/compositor --filter ./apps/** run build 0"])
        self.assertEqual({os.path.realpath(line.split("\t")[0]) for line in lines}, {os.path.realpath(self.root)})
        self.assertIsNone(page_build.wrong())

    def test_a_failed_step_told_with_its_output(self):
        self.corepack('print("ERR_PNPM_OUTDATED_LOCKFILE  Cannot install with frozen-lockfile")\nsys.exit(3)')
        with self.assertRaises(page_build.BuildError) as got:
            page_build.build(quiet=True)
        said = str(got.exception)
        self.assertIn(shutil.which("corepack") + " pnpm install --frozen-lockfile --ignore-scripts", said)
        self.assertIn("exit 3", said)
        self.assertIn("ERR_PNPM_OUTDATED_LOCKFILE", said)
        with open(self.log, encoding="utf-8") as fh:
            self.assertEqual(len(fh.read().splitlines()), 1)   # no build after a failed install

    def test_ensure_builds_what_is_out_of_date(self):
        self.corepack(self.builds())
        said = []
        page_build.ensure(said.append)
        self.assertEqual(said, ["the dashboard's page is not built: building it (the first time: the front end's "
                                "packages are installed first)"])
        self.assertIsNone(page_build.wrong())
        page_build.ensure(said.append)                     # up to date: nothing done, nothing said
        self.assertEqual(len(said), 1)

    def test_ensure_tells_a_failed_build(self):
        self.corepack('print("boom")\nsys.exit(1)')
        self.built_at(time.time() - 60)                    # built again (after a pull): quiet, its output told
        said = []
        page_build.ensure(said.append)
        self.assertEqual(said[0], "the dashboard's page is older than its source in frontend/ or apps/: building it")
        self.assertIn("boom", said[1])

    def test_ensure_leaves_a_package_without_its_source(self):
        os.remove(os.path.join(self.root, "pnpm-workspace.yaml"))
        said = []
        page_build.ensure(said.append)
        self.assertEqual(said, [])

    def test_by_hand_if_needed(self):
        self.built_at(time.time() + 60)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(page_build.main(["--if-needed"]), 0)
        self.assertIn("up to date", out.getvalue())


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
