"""The agent layer's own folder of a home, <home>/galaxia/agent_layer/ (DESIGN.md, "The end", step 13):

    agent.db             its database (store.py): the sessions it started, folders, watches, the state follower's
                         snapshot, ... -- each table declared by the module that keeps it
    gatherer_agent.md    the home's own instructions for a coordinator agent, where the reader wrote some
                         (agent_layer/coordination/coordination.py's `instructions`)
    logs/<session>.log   what each session's process printed (agent_layer/runtime/sessions.py's `log_path`)

Galaxia's folder of the home, <home>/galaxia/, is otherwise the application's (its server's galaxia_home.py), which
never opens this one: it reaches the agent layer through AgentAPI alone (tests/test_layers.py). What both
dashboards share on purpose stays where ag keeps it: ag's own files (home.py) -- the home's one database or each
group's, its config.toml, its listeners, its hook servers and logs -- since both run the same agents' context."""

import os
from typing import Optional

from home_kit import home

GALAXIA = "galaxia"                     # Galaxia's own folder of a home (application_layer/installer/finding.py's OWN)
FOLDER = "agent_layer"                  # the agent layer's own in it
DATABASE = "agent.db"
INSTRUCTIONS = "gatherer_agent.md"
LOGS = "logs"


def folder(root: Optional[str] = None) -> str:
    """The agent layer's own folder of the home `root` (None: the one it keeps to: home.HOME)."""
    return os.path.join(root or home.HOME, GALAXIA, FOLDER)


def database() -> str:
    return os.path.join(folder(), DATABASE)


def instructions_file() -> str:
    return os.path.join(folder(), INSTRUCTIONS)


def log_file(session_id: str) -> str:
    return os.path.join(folder(), LOGS, f"{session_id}.log")
