"""The two build steps pyproject.toml can't say.

The platform's page and the panel kit it serves, built from frontend/ into application_layer/server/static/ and
panel_kit/, and the shipped apps' panels and TypeScript backends (apps/<name>/panel/ into its dist/,
apps/<name>/backend/ into its dist/backend.mjs: Chat's, Settings' and the Monitor's panels, Chat's backend)
(build.mjs, at the repository's root, through application_layer/server/page_build.py) when a wheel is built from a checkout (`pip install .`, `pip install
git+...`), so the wheel carries them. With no Node to build them, the wheel goes without them: the agent layer alone needs no Node.
An editable install (`pip install -e .`) builds nothing: the platform builds them when it first starts. From an sdist
(PyPI's) they come built, and nothing runs.

The apps Galaxia ships (apps/, at the repository's root: no package), copied into the wheel's
application_layer/installer/apps/ -- after the build above, so with their backends built; not what their packages
install (node_modules) -- where the installer finds them once installed (finding.py's SHIPPED). An editable install
copies nothing: the installer finds them in the checkout. An sdist carries apps/ (MANIFEST.in)."""

import importlib.util
import os
import shutil

from setuptools import Command, setup
from setuptools.command.build import build
from setuptools.command.build_py import build_py
from setuptools.errors import SetupError

ROOT = os.path.dirname(os.path.abspath(__file__))


def _page_build():
    """application_layer/server/page_build.py (the way to build.mjs), loaded by its path: nothing is installed yet."""
    path = os.path.join(ROOT, "application_layer", "server", "page_build.py")
    spec = importlib.util.spec_from_file_location("_ag_page_build", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BuildPage(Command):
    description = "build the platform's page (frontend/compositor/ into application_layer/server/static/), in a checkout"
    user_options = []

    def initialize_options(self):
        self.editable_mode = False                   # set by an editable install: the platform builds it, from here

    def finalize_options(self):
        pass

    def run(self):
        page = _page_build()
        if self.editable_mode or not page.checkout() or not page.wrong():
            return
        try:
            page.build()
        except page.NoTools as exc:
            self.warn(f"the wheel goes without the platform's page: {exc}")
        except page.BuildError as exc:
            raise SetupError(str(exc)) from None

    # what an editable install asks of each build step: this one makes files in the source, nothing to map
    def get_outputs(self):
        return []

    def get_output_mapping(self):
        return {}

    def get_source_files(self):
        return []


class Build(build):
    sub_commands = [("build_page", None)] + build.sub_commands   # first: build_py then copies static/ into a wheel


class BuildPy(build_py):
    """build_py, and apps/ copied into the package (module doc): all of it, as it is in the checkout, but what a run
    or a build left there."""

    def run(self):
        super().run()
        shipped = os.path.join(ROOT, "apps")
        if getattr(self, "editable_mode", False) or not os.path.isdir(shipped):
            return
        shutil.copytree(shipped, os.path.join(self.build_lib, "application_layer", "installer", "apps"),
                        dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules"))


setup(cmdclass={"build": Build, "build_page": BuildPage, "build_py": BuildPy})
