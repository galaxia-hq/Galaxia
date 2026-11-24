"""galaxia_app.fileedit: a folder's files, each text file edited live -- the user, the actors and the file on disk
together, as Galaxia shares them (`galaxia.docs`) -- and any other file shown, for an app built on it (the Files app,
the LaTeX editor). Part of the platform: an editor of the shared files that any app showing files can use.

    backend.py    FileEdit: the App an app's backend subclasses -- its panel's requests (edit/..., mode, branches,
                  files/changes), its mode, its agents' file tools (<app>_read, _edit, _write, _open) and the guard on
                  their own edit tools
    chooser.py    the system's Open dialog and file manager, on the dashboard's machine

Its panel's code is Galaxia's, served to every app's panel beside the panel kit (/_ag/lib/fileedit/...: page.js,
editor*.js, recent.js, plain.js, start.js -- ES modules, which the app's own module, its panel's entry, imports --
editor.css, panel.css, and vendor/editor.js, CodeMirror and Yjs, built by application_layer/app_kit/js/fileedit-src).
The app's module gives its own parts to edAdd (editor.js), then starts the panel (start.js's edStart), which connects
it (`Galaxia.connect()`).

Standard library only, as galaxia_app is."""

from . import chooser  # noqa: F401
from .backend import (FILE_TOOLS, MODES, ON_DISK, USER, FileEdit, Refusal, body_of, resolve,  # noqa: F401
                      status_of)

__all__ = ["FileEdit", "Refusal", "MODES", "ON_DISK", "USER", "FILE_TOOLS", "body_of", "resolve", "status_of",
           "chooser"]
