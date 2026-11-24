"""Filer's backend (app.toml): galaxia_app.fileedit's FileEdit, as it is."""
from galaxia_app.fileedit import FileEdit


class Filer(FileEdit):
    CALLED = "Filer"
    label = "Filer"
