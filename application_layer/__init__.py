"""The application layer's old name, kept a release as a forwarder (DESIGN.md, "Step 15", 15.12b): it goes in 15.13.

What was here moved into galaxia/ in step 15.12b (DESIGN.md, "Step 15", section 4):

    application_layer/interface/     the contract as data -> galaxia/platform/protocols/; its Python, galaxia_interface,
                                     -> galaxia/sdk/galaxia_interface/
    application_layer/sdk/           galaxia_app -> galaxia/sdk/galaxia_app/ (galaxia/sdk/pyproject.toml: the SDK,
                                     installable alone, galaxia_interface with it)
    application_layer/testing/       the test harness -> galaxia.testing (application_layer.testing forwards to it:
                                     testing/__init__.py)
    application_layer/installer/index.toml, server/static/, server/panel_kit/, a wheel's installer/apps/
                                     -> galaxia/platform/{index.toml,static,panel_kit,apps}

`import galaxia_app` and `import galaxia_interface` are as they were: their own packages, now in galaxia/sdk/, put
first on sys.path by `import galaxia` (galaxia/__init__.py), which this does. As before, it refuses to be imported after
either of them was imported from elsewhere: put the checkout's galaxia/sdk first on PYTHONPATH, or import this (or
galaxia) first."""

import os as _os
import sys as _sys

import galaxia as _galaxia

#: The folder galaxia_app (the SDK) is in, in a checkout: galaxia/sdk.
LIBRARY_ROOT = _galaxia.SDK_ROOT
#: The folder galaxia_interface is in, in a checkout: the same, galaxia/sdk (its data in galaxia/platform/protocols).
INTERFACE_ROOT = _galaxia.SDK_ROOT


def _first(root: str, package: str) -> None:
    """`package` found in `root` (a checkout's), or ImportError if another copy of it was imported already."""
    if not _os.path.isfile(_os.path.join(root, package, "__init__.py")):
        return                                         # installed from a wheel: the package is its own there
    had = _sys.modules.get(package)
    where = _os.path.dirname(_os.path.abspath(getattr(had, "__file__", "") or ""))
    if had is not None and where != _os.path.join(root, package):
        raise ImportError(f"{package} was imported from {where} before application_layer from "
                          f"{_os.path.dirname(_os.path.abspath(__file__))}: import galaxia (or application_layer) "
                          f"first, or put {root} first on PYTHONPATH, so that this checkout's {package} is the one used")
    if root in _sys.path:
        _sys.path.remove(root)
    _sys.path.insert(0, root)


_first(INTERFACE_ROOT, "galaxia_interface")
_first(LIBRARY_ROOT, "galaxia_app")
