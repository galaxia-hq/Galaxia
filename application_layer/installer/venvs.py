"""An app's own Python environment -- the Python SDK's now (galaxia_app.environment; DESIGN.md, "Step 15", choice 9),
which the TypeScript platform's installer runs as a command (`python -m galaxia_app.environment make FOLDER`) and this
installer calls in its own process, so both make the same environment: an app with dependencies gets one of its own as
it is installed (installing.py), at <its folder>/.venv, galaxia_app installed in it first and its dependencies after;
an app with none runs on Galaxia's own Python (the platform's apps/process.py says where).

Kept here, its names those of galaxia_app.environment, for the Python installer and server until they go (15.12):

    dependencies(folder), package(folder), python(folder), interpreter(folder), make(folder), library_wheels(dir);
    VENV, REQUIREMENTS, PIP_WAIT, VenvError"""

from galaxia_app.environment import (PIP_WAIT, REQUIREMENTS, VENV, VenvError, dependencies,  # noqa: F401
                                     interpreter, library_wheels, make, package, python)
