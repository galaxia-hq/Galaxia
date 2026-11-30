"""A tool call's files (DESIGN.md, "Utilities: `galaxia/utils/`, the plan"):

    shell.py   what a call says it did to files, read from its words alone: the files a shell command reads and
               changes, a codex patch's, a code-mode script's calls. Standard library only
    watch.py   which files change under a folder, as the operating system reports them: FSEvents on macOS through
               watchdog (declared in pyproject.toml, for macOS alone), inotify on Linux through the C library

Nothing is imported here.
"""
