"""The Files app (app.toml): a folder's files, any of them opened -- a text file edited plain, saved whole (FileEdit's
`edit/text` and `edit/put`: no live document, no mode, no conflicts), any other shown -- with which actors changed
which files lately, and where. All of it galaxia_app.fileedit's; its agents' one tool is files_open, and its agents'
own edit tools are theirs (no guard). A plain program, run as its manifest says (`python -m galaxia_files.backend`).

It takes over the Editor's instances (the app it was, before it and the LaTeX editor were made of it: `replaces`) that
the LaTeX editor does not want (a folder with no LaTeX source at its top: the LaTeX editor's `takes_over`; its own,
the default)."""

from galaxia_app import connect
from galaxia_app.fileedit import FileEdit


def setup(galaxia):
    """The Files app's handlers, registered on `galaxia`: FileEdit's, its files edited plain."""
    return FileEdit(galaxia, called="Files app", tools=("open",), guard=False)


if __name__ == "__main__":
    galaxia = connect()
    setup(galaxia)
    galaxia.run()
