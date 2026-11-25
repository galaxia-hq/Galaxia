"""The application layer: the platform apps run on, and what they are written with (DESIGN.md, "The application layer").

    interface     galaxia_interface, the contract between Galaxia and its apps: the definition of the `galaxia`
                  object as data (both tiers), the wire protocol, the manifest's format, the capability rules, the
                  formats, and the test vectors any implementation passes (its own package and pyproject:
                  `import galaxia_interface`; interface/README.md, its specification)
    sdk           galaxia_app, what a Python app is written with: the `galaxia` object over the app's stdin and stdout,
                  FakeGalaxia, the conformance check (its own package and pyproject: `import galaxia_app`)
    server        the dashboard's server: its routes, its views of the agents, the sync hub, the apps' host and their
                  tool gateway (`/mcp`), and the page it serves (built from frontend/)
    installer     installing apps: where they are, which Galaxia ships, each one's environment, Galaxia's index
                  (index.toml), a home's first run
    testing       what an app's own repository tests itself with against an installed Galaxia (testing/README.md)
    app_kit/js    galaxia_app.fileedit's panel, which the server serves every panel (not a package)
    dashboard     the server by its old name, deprecated: only `python -m application_layer.dashboard[.page_build]`

Galaxia comes with no app but its first party ones (apps/ at the repository's root): each other is a repository of its
own, listed by the installer's index.toml and installed from git by a home's first run (installer/first_run.py). The
layer reaches the agent layer only through agent_layer.api; tests/test_layers.py checks it.

`import galaxia_interface` and `import galaxia_app` find this checkout's copies, wherever this package was imported
from: run from a checkout (the main clone, a worktree on PYTHONPATH, an editable install of it), their folders
application_layer/interface/ and application_layer/sdk/ are put first on sys.path here, before anything imports
either -- so an editable install of another checkout, which maps them to its own copies, is never asked. A wheel has
no such folders: both are installed beside this package (pyproject.toml's package-dir), from the same build.
"""

import os as _os
import sys as _sys

_HERE = _os.path.dirname(_os.path.abspath(__file__))
#: The folder galaxia_app (the SDK) is in, in a checkout.
LIBRARY_ROOT = _os.path.join(_HERE, "sdk")
#: The folder galaxia_interface is in, in a checkout.
INTERFACE_ROOT = _os.path.join(_HERE, "interface")


def _first(root: str, package: str) -> None:
    """`package`, found in `root`, put first on sys.path; ImportError if another copy of it was imported already."""
    if not _os.path.isfile(_os.path.join(root, package, "__init__.py")):
        return                                         # installed from a wheel: the package is its own there
    if root in _sys.path:
        _sys.path.remove(root)
    _sys.path.insert(0, root)
    had = _sys.modules.get(package)
    where = _os.path.dirname(_os.path.abspath(getattr(had, "__file__", "") or ""))
    if had is not None and where != _os.path.join(root, package):
        raise ImportError(f"{package} was imported from {where} before application_layer from {_HERE}: import "
                          f"application_layer first, or put {root} first on PYTHONPATH, so that this checkout's "
                          f"{package} is the one used")


_first(INTERFACE_ROOT, "galaxia_interface")
_first(LIBRARY_ROOT, "galaxia_app")
