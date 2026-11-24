"""An app's own Python: an app with dependencies -- its requirements.txt, or its pyproject.toml's [project]
dependencies -- gets a virtual environment of its own as it is installed (installing.py), at <its folder>/.venv, with
galaxia_app installed in it first (this Galaxia's copy: what it was written against speaks with this dashboard) and its
dependencies after. An app with none runs on Galaxia's own Python, galaxia_app found on its path (the dashboard's
apps/process.py says where).

    dependencies(folder)    what it needs installed: its requirements.txt's lines, else its pyproject's dependencies
    python(folder)          its environment's interpreter, if it has one
    interpreter(folder)     the Python its `python` command runs on: its environment's, else Galaxia's
    make(folder)            its environment made (again), galaxia_app and its dependencies installed -> its interpreter;
                            VenvError, with pip's last words, when that fails
    library_wheel(dir)      galaxia_app as a wheel, made from the copy this process imports: installed with no network
                            and no build, whether Galaxia runs from a checkout or from a wheel of its own

Standard library (and pip, in the environment it makes) only."""

import base64
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from typing import List, Optional

VENV = ".venv"
REQUIREMENTS = "requirements.txt"
PIP_WAIT = 900.0                  # seconds an install may take: a large dependency, a slow network


class VenvError(RuntimeError):
    """Why an app's environment couldn't be made, in words the user reads."""


def dependencies(folder: str) -> List[str]:
    """What the app in `folder` needs installed: its requirements.txt's requirements (as pip reads them: a `-r` line
    goes too), else its pyproject.toml's [project] dependencies; [] for none."""
    req = os.path.join(folder, REQUIREMENTS)
    if os.path.isfile(req):
        with open(req, encoding="utf-8") as fh:
            lines = [ln.split("#", 1)[0].strip() for ln in fh]
        return [ln for ln in lines if ln]
    try:
        with open(os.path.join(folder, "pyproject.toml"), "rb") as fh:
            deps = (tomllib.load(fh).get("project") or {}).get("dependencies") or []
    except (OSError, tomllib.TOMLDecodeError, AttributeError):
        return []
    return [str(d) for d in deps if isinstance(d, str) and d.strip()]


def python(folder: str) -> Optional[str]:
    """The interpreter of the app's own environment, if it has one."""
    for rel in (("bin", "python"), ("Scripts", "python.exe")):
        path = os.path.join(folder, VENV, *rel)
        if os.path.isfile(path):
            return path
    return None


def interpreter(folder: str) -> str:
    """The Python an app's `python` runs on: its environment's, else Galaxia's own."""
    return python(folder) or sys.executable


def make(folder: str, base: Optional[str] = None) -> str:
    """The app's environment at <folder>/.venv, made afresh from `base` (Galaxia's Python): galaxia_app installed, then
    its dependencies -> its interpreter. VenvError: it couldn't be."""
    where = os.path.join(folder, VENV)
    shutil.rmtree(where, ignore_errors=True)
    _run([base or sys.executable, "-m", "venv", where], folder, "Python couldn't make its environment")
    py = python(folder)
    if py is None:
        raise VenvError(f"{where}: made, but holds no Python")
    with tempfile.TemporaryDirectory(prefix="galaxia-app-wheel-") as tmp:
        wheel = library_wheel(tmp)
        _run([py, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--no-index", "--no-deps", wheel],
             folder, "galaxia_app couldn't be installed in its environment")
    req = os.path.join(folder, REQUIREMENTS)
    deps = dependencies(folder)
    if os.path.isfile(req):
        _run([py, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", REQUIREMENTS], folder,
             f"its {REQUIREMENTS} couldn't be installed")
    elif deps:
        _run([py, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *deps], folder,
             "its pyproject.toml's dependencies couldn't be installed")
    return py


def _run(cmd: List[str], cwd: str, failed: str) -> None:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")}
    try:
        got = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=PIP_WAIT, env=env,
                             stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise VenvError(f"{failed}: it took over {int(PIP_WAIT)} s") from None
    except OSError as exc:
        raise VenvError(f"{failed}: {exc}") from None
    if got.returncode != 0:
        said = [ln.strip() for ln in (got.stderr or got.stdout or "").splitlines() if ln.strip()]
        raise VenvError(f"{failed}: {said[-1] if said else f'exit status {got.returncode}'}")


def library_wheel(directory: str) -> str:
    """galaxia_app, as this process imports it, made a wheel in `directory` -> its path (module doc)."""
    import galaxia_app                                          # (this Galaxia's: application_layer puts it first)
    root = os.path.dirname(os.path.abspath(galaxia_app.__file__))
    version = galaxia_app.__version__
    dist = f"galaxia_app-{version}.dist-info"
    path = os.path.join(directory, f"galaxia_app-{version}-py3-none-any.whl")
    files = {}
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in sorted(names):
            if name.endswith((".pyc", ".pyo")):
                continue
            full = os.path.join(folder, name)
            with open(full, "rb") as fh:
                files["galaxia_app/" + os.path.relpath(full, root).replace(os.sep, "/")] = fh.read()
    files[f"{dist}/METADATA"] = (f"Metadata-Version: 2.1\nName: galaxia-app\nVersion: {version}\n"
                                 f"Summary: What a Galaxia app is written with\nRequires-Python: >=3.11\n").encode()
    files[f"{dist}/WHEEL"] = b"Wheel-Version: 1.0\nGenerator: galaxia\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    record = []
    for name, data in files.items():
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        record.append(f"{name},sha256={digest},{len(data)}")
    record.append(f"{dist}/RECORD,,")
    files[f"{dist}/RECORD"] = ("\n".join(record) + "\n").encode()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path
