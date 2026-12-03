"""An app's own Python (the Python SDK's galaxia_app.environment; application_layer/installer/venvs.py its old name):
an app with dependencies installed gets a virtual environment of its own, galaxia_app (this checkout's) installed in it
first and its dependencies after -- from its requirements.txt or its pyproject.toml -- and its process runs on it,
nothing of Galaxia's on its path; an app with none runs on Galaxia's Python. The same made by the SDK's command, `python
-m galaxia_app.environment make FOLDER`, as the TypeScript platform's installer runs it (DESIGN.md, "Step 15", choice
9). No network: the dependency here is a wheel made by the test, galaxia_app a wheel made from this checkout's copy."""

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import application_layer  # noqa: E402,F401 - this checkout's galaxia_app first
import galaxia_app  # noqa: E402
import galaxia_interface  # noqa: E402
from application_layer.installer import installing, venvs  # noqa: E402
from galaxia_app import environment  # noqa: E402
from application_layer.server.apps import process  # noqa: E402

TOML = """
name = "deps"
label = "Deps"
version = "1"
galaxia = "1.0"

[backend]
command = ["python", "-m", "app"]

[[tools]]
name = "where"
description = "Where it runs."
"""

APP = '''
import os, sys
import galaxia_app, tinydep
from galaxia_app import connect


def setup(galaxia):
    galaxia.tools.handle("where", lambda here, args, caller: {
        "python": sys.executable, "library": galaxia_app.__file__, "version": galaxia_app.__version__,
        "dep": tinydep.VALUE, "pythonpath": os.environ.get("PYTHONPATH")})


if __name__ == "__main__":
    galaxia = connect()
    setup(galaxia)
    galaxia.run()
'''


def tiny_wheel(directory: str) -> str:
    """A dependency's wheel, made here: tinydep 1.0, VALUE 42."""
    files = {"tinydep/__init__.py": b"VALUE = 42\n",
             "tinydep-1.0.dist-info/METADATA": b"Metadata-Version: 2.1\nName: tinydep\nVersion: 1.0\n",
             "tinydep-1.0.dist-info/WHEEL": b"Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n"}
    record = [f"{n},sha256={base64.urlsafe_b64encode(hashlib.sha256(d).digest()).rstrip(b'=').decode()},{len(d)}"
              for n, d in files.items()] + ["tinydep-1.0.dist-info/RECORD,,"]
    files["tinydep-1.0.dist-info/RECORD"] = ("\n".join(record) + "\n").encode()
    path = os.path.join(directory, "tinydep-1.0-py3-none-any.whl")
    with zipfile.ZipFile(path, "w") as z:
        for n, d in files.items():
            z.writestr(n, d)
    return path


class VenvTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.wheel = tiny_wheel(self.tmp)

    def app(self, name="deps", requirements=None, pyproject=None, toml=TOML):
        src = os.path.join(self.tmp, "src-" + name)
        os.makedirs(src)
        with open(os.path.join(src, "app.toml"), "w") as fh:
            fh.write(toml.replace('name = "deps"', f'name = "{name}"'))
        with open(os.path.join(src, "app.py"), "w") as fh:
            fh.write(textwrap.dedent(APP))
        if requirements is not None:
            with open(os.path.join(src, "requirements.txt"), "w") as fh:
                fh.write(requirements)
        if pyproject is not None:
            with open(os.path.join(src, "pyproject.toml"), "w") as fh:
                fh.write(pyproject)
        os.makedirs(os.path.join(src, ".venv", "bin"))             # a venv of its source's: never copied
        return src

    def install(self, src):
        return installing.install(self.home, installing.stage(self.home, src).id)

    def test_an_app_with_requirements_runs_on_an_environment_of_its_own(self):
        m = self.install(self.app(requirements=f"# what it needs\n{self.wheel}\n"))
        py = venvs.python(m.folder)
        self.assertEqual(py, os.path.join(m.folder, ".venv", "bin", "python"))
        self.assertEqual(venvs.interpreter(m.folder), py)
        p = process.AppProcess(m.name, m.folder, m.backend.command, lambda *a: None,
                               log=process.Log(os.path.join(self.tmp, "log")))
        self.addCleanup(p.stop)
        got = p.request("tool", {"instance": {"id": "i1"}, "tool": "where", "args": {}, "caller": {}}, 60)
        where = json.loads(got["content"][0]["text"])
        real = os.path.realpath
        self.assertEqual(real(os.path.dirname(where["python"])), real(os.path.dirname(py)))   # its own, not Galaxia's
        self.assertTrue(real(where["library"]).startswith(real(os.path.join(m.folder, ".venv"))))   # installed in it
        self.assertEqual(where["version"], galaxia_app.__version__)
        self.assertEqual(where["dep"], 42)
        self.assertIsNone(where["pythonpath"])                      # nothing of Galaxia's on its path

    def test_its_library_is_this_checkout_s_copy(self):
        m = self.install(self.app(requirements=f"{self.wheel}\n"))
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
        said = subprocess.run([venvs.python(m.folder), "-c", "import galaxia_app.protocol as p, inspect; "
                               "print(inspect.getsource(p))"], capture_output=True, text=True, env=env, timeout=60)
        with open(os.path.join(ROOT, "application_layer", "interface", "galaxia_interface", "protocol.py")) as fh:
            self.assertEqual(said.stdout.rstrip("\n"), fh.read().rstrip("\n"))

    def test_an_app_with_pyproject_dependencies(self):
        src = self.app(name="proj", pyproject=f'[project]\nname = "proj"\nversion = "1"\n'
                                              f'dependencies = ["tinydep @ file://{self.wheel}"]\n')
        self.assertEqual(venvs.dependencies(src), [f"tinydep @ file://{self.wheel}"])
        m = self.install(src)
        done = subprocess.run([venvs.python(m.folder), "-c", "import tinydep, galaxia_app; print(tinydep.VALUE)"],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stdout.strip(), "42", done.stderr)

    def test_an_app_laid_out_as_a_package(self):
        """Its modules a package of their own (pkgapp/), its command naming it, its dependencies its pyproject's: its
        folder installed in its environment as `pip install -e .` installs one -- importable by its package's name from
        anywhere its Python runs -- and its process found it in its folder."""
        src = self.app(name="pkgapp", toml=TOML.replace('"-m", "app"]', '"-m", "pkgapp.backend"]'),
                       pyproject=f'[project]\nname = "pkgapp"\nversion = "1"\n'
                                 f'dependencies = ["tinydep @ file://{self.wheel}"]\n')
        os.makedirs(os.path.join(src, "pkgapp"))
        os.replace(os.path.join(src, "app.py"), os.path.join(src, "pkgapp", "backend.py"))
        with open(os.path.join(src, "pkgapp", "__init__.py"), "w"):
            pass
        self.assertEqual(venvs.package(src), "pkgapp")
        self.assertIsNone(venvs.package(self.app(name="flat", pyproject='[project]\nname = "flat"\n')))   # no package
        m = self.install(src)
        elsewhere = tempfile.mkdtemp(dir=self.tmp)
        done = subprocess.run([venvs.python(m.folder), "-c", "import pkgapp.backend as b, tinydep; print(b.__file__)"],
                              cwd=elsewhere, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(os.path.realpath(done.stdout.strip()),
                         os.path.realpath(os.path.join(m.folder, "pkgapp", "backend.py")))   # the installed copy's
        p = process.AppProcess(m.name, m.folder, m.backend.command, lambda *a: None,
                               log=process.Log(os.path.join(self.tmp, "log-pkg")))
        self.addCleanup(p.stop)
        got = p.request("tool", {"instance": {"id": "i1"}, "tool": "where", "args": {}, "caller": {}}, 60)
        self.assertEqual(json.loads(got["content"][0]["text"])["dep"], 42)

    def test_an_app_with_none_runs_on_galaxia_s_python(self):
        m = self.install(self.app(name="plain"))
        self.assertEqual(venvs.dependencies(m.folder), [])
        self.assertFalse(os.path.exists(os.path.join(m.folder, ".venv")))   # its source's not copied either
        self.assertEqual(venvs.interpreter(m.folder), sys.executable)
        self.assertEqual(process.command_of(["python", "-m", "x"], m.folder)[0], sys.executable)
        self.assertEqual(process.command_of(["node", "x.js"], m.folder), ["node", "x.js"])

    def test_requirements_that_can_t_be_installed_leave_nothing_installed(self):
        missing = os.path.join(self.tmp, "nothing-0.1-py3-none-any.whl")
        with self.assertRaises(installing.InstallError) as ctx:
            self.install(self.app(name="broke", requirements=f"{missing}\n"))
        self.assertIn("requirements.txt couldn't be installed", str(ctx.exception))
        self.assertFalse(os.path.exists(os.path.join(self.home, "galaxia", "apps", "broke", "app.toml")))

    def test_the_library_s_wheels_hold_every_module_and_its_data_and_install_with_no_network(self):
        interface, library = venvs.library_wheels(self.tmp)
        for wheel, package in ((interface, galaxia_interface), (library, galaxia_app)):
            with zipfile.ZipFile(wheel) as z:
                names = set(z.namelist())
            here = os.path.dirname(os.path.abspath(package.__file__))
            name = package.__name__
            self.assertLessEqual({f"{name}/{n}" for n in os.listdir(here) if n.endswith(".py")}, names)
            self.assertIn(f"{name}-{package.__version__}.dist-info/RECORD", names)
        with zipfile.ZipFile(interface) as z:                       # the definition, as data, with its code
            self.assertIn("galaxia_interface/data/definition.json", z.namelist())


class CommandTest(unittest.TestCase):
    """The SDK's command, as a platform in another language runs it: on Galaxia's Python, this checkout's galaxia_app
    first on its path, nothing else of Galaxia's (galaxia_app.environment's module doc)."""

    setUp, app = VenvTest.setUp, VenvTest.app

    def command(self, *args):
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV",
                                                                 "GALAXIA_APP")}
        env["PYTHONPATH"] = application_layer.LIBRARY_ROOT
        return subprocess.run([sys.executable, "-P", "-m", "galaxia_app.environment", *args], capture_output=True,
                              text=True, env=env, timeout=600, cwd=self.tmp)

    def test_the_command_makes_the_same_environment(self):
        src = self.app(requirements=f"{self.wheel}\n")
        shutil.rmtree(os.path.join(src, ".venv"))
        self.assertEqual(venvs.make, environment.make)                         # (the installer's name for it)
        got = self.command("make", src, "--if-needed")
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertEqual(got.stdout.strip(), os.path.join(src, ".venv", "bin", "python"))
        done = subprocess.run([got.stdout.strip(), "-c", "import tinydep, galaxia_app, galaxia_interface; "
                               "print(tinydep.VALUE, galaxia_app.__version__)"],
                              capture_output=True, text=True, timeout=60, env={"PATH": os.environ.get("PATH", "")})
        self.assertEqual(done.stdout.split(), ["42", galaxia_app.__version__], done.stderr)
        self.assertEqual(self.command("dependencies", src).stdout.splitlines(), [self.wheel])

    def test_none_needed_none_made_and_a_failure_said(self):
        plain = self.app(name="plain")
        shutil.rmtree(os.path.join(plain, ".venv"))
        got = self.command("make", plain, "--if-needed")
        self.assertEqual((got.returncode, got.stdout, got.stderr), (0, "", ""))
        self.assertFalse(os.path.exists(os.path.join(plain, ".venv")))
        broke = self.app(name="broke", requirements=f"{os.path.join(self.tmp, 'nothing-0.1-py3-none-any.whl')}\n")
        got = self.command("make", broke, "--if-needed")
        self.assertEqual(got.returncode, 1)
        self.assertEqual(got.stdout, "")
        self.assertTrue(got.stderr.startswith("its requirements.txt couldn't be installed: "), got.stderr)


if __name__ == "__main__":
    unittest.main()
