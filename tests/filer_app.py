"""Filer (tests/filer/), the test app Galaxia's own tests of galaxia_app.fileedit use: its folder, its backend's setup
(loaded from its package's file, filer/backend.py, as its process runs it), and the shared files as the fake Galaxia is
given them -- the dashboard's own (livedocs), by the definition's names, each refusal the protocol's (Invalid), as the
dashboard's are."""
import importlib.util
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import application_layer  # noqa: E402,F401 - this checkout's galaxia_app first
from application_layer.server import livedocs  # noqa: E402
from galaxia_interface.errors import Invalid  # noqa: E402

FILER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "filer")


def filer():
    """Filer's backend's setup(galaxia) (filer/backend.py's), for FakeGalaxia."""
    spec = importlib.util.spec_from_file_location("filer_backend", os.path.join(FILER, "filer", "backend.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.setup


class Shared:
    """The dashboard's shared files (livedocs), as the fake Galaxia serves docs.* with them."""

    def __init__(self, live=None):
        self.live = live or livedocs.LiveDocs()

    @staticmethod
    def _call(f, *args):
        try:
            return f(*args)
        except (ValueError, OSError) as exc:            # livedocs.DocError is a ValueError
            raise Invalid(str(exc)) from None

    def listing(self, dir, root, since=None):  # noqa: A002 - the definition's name
        return self._call(self.live.listing, dir, root, since)

    def about(self, path, root):
        return self._call(livedocs.about, path, root)

    def files(self, dir, root):  # noqa: A002
        return self._call(livedocs.file_list, dir, root)

    def create(self, path, root, folder=False):
        return self._call(livedocs.create, path, root, folder)
