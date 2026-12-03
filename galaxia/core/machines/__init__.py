"""Machines, in core (DESIGN.md, "Step 23", 5): every machine runs the same supervisor; to anything above core a machine
is a supervisor's socket -- run/supervisor.sock for the home, run/machines/<name>/supervisor.sock for another, reached
through its link (galaxia/core/link). Standard library, galaxia.core and galaxia.utils alone.

    store.py      the list, <home>/machines.json (0600): each {name, reach, home}; the home itself, `local`, never listed
    service.py    the machines service (core's, on rpc: machines.json, its client machines_client.py): add, remove,
                  list, state, watch; a link kept up to each machine, tried again with backoff; who may do what there
                  (the home's supervisor's `whois`, then hello `as` that client there)
    bundle.py     what a machine is sent: the loader (loader.py, run there from one line), then the bundle -- the
                  supervisor, its terminal library, the link's far end -- so a machine needs only Python 3

Nothing is imported here.
"""
