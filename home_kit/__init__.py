"""The home both layers keep their data in: a kit of its own, like harness_kit and app_kit (DESIGN.md, "Plan").

    home     where the context manager's home is (AG_HOME, default ~/.ag), and how ag lays it out
    store    the dashboard's own database there, <home>/dashboard.db: each table declared by the module that keeps it
    ptys     a process in a pseudo-terminal of its own, and what it printed: an agent's terminal's, a plain shell's

It imports neither layer (agent_layer, ag_dashboard) nor the apps (app_kit, ag_apps); tests/test_layers.py checks it.
Until stage 3's untangling, store.py loads the modules that declare its tables by their names (OWNERS), both layers'.
"""
