"""The application layer: the platform apps run on, and what they are written with (DESIGN.md, "The application layer").

    server        the dashboard's server: its routes, its views of the agents, the sync hub, the apps' host and their
                  tool gateway (`/mcp`), and the page it serves (built from frontend/)
    installer     installing apps: where they are, which Galaxia ships, each one's environment, Galaxia's index
                  (index.toml), a home's first run
    galaxia_app   what an app is written with: the `galaxia` object over the app's stdin and stdout (its own package,
                  its own pyproject: `import galaxia_app`)
    testing       what an app's own repository tests itself with against an installed Galaxia (testing/README.md)
    app_kit/js    the panel kit the server serves every panel (not a package: a folder of the page's code)
    dashboard     the server by its old name, deprecated: only `python -m application_layer.dashboard[.page_build]`

Galaxia comes with no app but its first party ones (apps/ at the repository's root, none yet): each other is a
repository of its own, listed by the installer's index.toml and installed from git by a home's first run
(installer/first_run.py). The layer reaches the agent layer only through agent_layer.api; tests/test_layers.py checks
it.

`import galaxia_app` finds this checkout's copy, wherever this package was imported from: run from a checkout (the
main clone, a worktree on PYTHONPATH, an editable install of it), its folder application_layer/galaxia_app/ is put first
on sys.path here, before anything imports galaxia_app -- so an editable install of another checkout, which maps
galaxia_app to its own copy, is never asked. A wheel has no such folder: galaxia_app is installed beside this package
(pyproject.toml's package-dir), from the same build.
"""

import os as _os
import sys as _sys

LIBRARY_ROOT = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "galaxia_app")


def _galaxia_app_first() -> None:
    if not _os.path.isfile(_os.path.join(LIBRARY_ROOT, "galaxia_app", "__init__.py")):
        return                                         # installed from a wheel: galaxia_app is its own package there
    if LIBRARY_ROOT in _sys.path:
        _sys.path.remove(LIBRARY_ROOT)
    _sys.path.insert(0, LIBRARY_ROOT)
    had = _sys.modules.get("galaxia_app")
    where = _os.path.dirname(_os.path.abspath(getattr(had, "__file__", "") or ""))
    if had is not None and where != _os.path.join(LIBRARY_ROOT, "galaxia_app"):
        raise ImportError(f"galaxia_app was imported from {where} before application_layer from "
                          f"{_os.path.dirname(LIBRARY_ROOT)}: import application_layer first, or put {LIBRARY_ROOT} "
                          f"first on PYTHONPATH, so that this checkout's galaxia_app is the one used")


_galaxia_app_first()
