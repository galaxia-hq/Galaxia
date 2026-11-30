"""The supervisor (DESIGN.md, "Steps 16-21: one repo, the plan", 3.2): core's process that runs every other process of a
home and holds agents' terminals -- supervisor.py, beside this, run as a script (it imports of Galaxia only its
standard-library terminal library, galaxia/utils/terminal/ptys.py, and nothing of this package). Its clients reach it
over its socket: galaxia/core/clients/supervisor.py."""
