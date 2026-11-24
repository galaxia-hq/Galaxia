"""The Files app (app.toml): a folder's files, any of them opened -- a text file edited plain, saved whole (FileEdit's
`edit/text` and `edit/put`: no live document, no mode, no conflicts), any other shown -- with which actors changed
which files lately, and where. All of it galaxia_app.fileedit's; its agents' one tool is files_open, and its agents'
own edit tools are theirs (no guard). Run as a process of its own: `python -m galaxia_app.run backend:FilesApp`.

It takes over the Editor's instances (the app it was, before it and the LaTeX editor were made of it: `replaces`) that
the LaTeX editor does not want (a folder with no LaTeX source at its top: the LaTeX editor's `takes_over`; its own,
the default)."""

from galaxia_app import run
from galaxia_app.fileedit import FileEdit


class FilesApp(FileEdit):
    CALLED = "Files app"
    label = "Files"
    TOOLS = ("open",)
    GUARD = False


if __name__ == "__main__":
    run(FilesApp)
