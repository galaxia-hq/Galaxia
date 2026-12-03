"""The executor (apps/executor/; DESIGN.md, "Step 23", 4): the tools that touch a machine -- commands, files, search --
as an app's tools, run on the machine its backend runs on. An instance is a folder there: its commands run in it,
and no path outside it (and the folders its agents may also use, and the temporary folder) is reached. The agent
layer's translations call its tools in place of a harness's own (phase 23.3); the platform routes them to it (23.4).

    backend.py    setup(galaxia): its tools registered; `python -m executor.backend`, its program
    commands.py   run, output, input, stop: each command a supervisor process of the backend's own
    files.py      read, write, replace, list, stat, remove, move, mkdir: atomic writes, preconditions by sha256
    search.py     grep, glob: ripgrep where installed, else Python's
    places.py     where a path may be: the instance's folders and the temporary folder
    records.py    what it records -- file_touched (what each call read and changed), executor.ran (a command, its
                  code, how long) -- and the edit guard asked before a write

Of Galaxia it imports only the app SDK (galaxia_app) and the supervisor's client (galaxia.core.clients.supervisor):
it is to run on machines that carry those alone. Standard library otherwise."""
