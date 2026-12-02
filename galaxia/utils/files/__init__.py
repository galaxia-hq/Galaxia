"""A tool call's files (DESIGN.md, "Utilities: `galaxia/utils/`, the plan"):

    shell.py   what a call says it did to files, read from its words alone: the files a shell command reads and
               changes, a codex patch's, a code-mode script's calls. Standard library only
    watch.py   which files change under a folder, as the operating system reports them: FSEvents on macOS through
               watchdog (declared in pyproject.toml, for macOS alone), inotify on Linux through the C library
    touches.py what an answer's calls did to files, found on disk: what each read and changed, checked against the
               files (the file activity app's, apps/file_activity/), and the record of it (`file_touched`)
    mentions.py the files a conversation names, and which of them changed on disk since a moment (the change notices)
    git_found.py what git did to files, as a reader of the records found it (the agent layer's knowledge), kept in
               this process and in a database the reader hands it, read on from where it was read up to
    rules.json the one list of what is left out or marked (rules.py reads it): hidden folders, __pycache__,
               node_modules and ~/Library always; Galaxia's home, ~/.claude and ~/.codex unless a call says it writes
               the file (the user's choice 2); temporary folders marked

Nothing is imported here.
"""
