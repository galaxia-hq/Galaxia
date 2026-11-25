"""Filer's backend (app.toml): galaxia_app.fileedit's FileEdit, as it is -- a plain program, run as its manifest says
(`python -m filer.backend`); Galaxia's tests give `setup` to FakeGalaxia (tests/filer_app.py)."""
from galaxia_app import connect
from galaxia_app.fileedit import FileEdit


def setup(galaxia):
    """Filer's handlers, registered on `galaxia`: FileEdit's, all of them."""
    return FileEdit(galaxia, called="Filer")


if __name__ == "__main__":
    galaxia = connect()
    setup(galaxia)
    galaxia.run()
