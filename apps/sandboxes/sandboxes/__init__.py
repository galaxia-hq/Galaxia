"""Sandboxes (apps/sandboxes/; DESIGN.md, "Step 23", 23.6): the machines Galaxia runs agents' commands on -- added
(a server over SSH, a gcloud VM, a container on this Mac or on one of those, any command that runs Python there) and
removed, a folder of this Mac copied onto one, and a task's commands run on one (an executor window there, in the task).
On no tool call's path: it only adds machines and puts executor windows in tasks; the platform routes the calls.

    backend.py    setup(galaxia): the panel's requests and the task menu's command; `python -m sandboxes.backend`
    sandboxes.py  what it does, as jobs of steps: add, remove, run a task's commands on a machine
    reach.py      how a machine is reached, by kind: its reach (a command that runs Python there) and its transport
    runner.py     commands run on this Mac (ssh, gcloud, docker, as the user's own); a machine's Python tested
    copying.py    a folder copied onto a machine: what of it (git's files, else all), a tar streamed over the transport
    kept.py       what it made, in its data folder (sandboxes.json): the only things it removes

Of Galaxia it imports only the app SDK (galaxia_app). Standard library otherwise."""
