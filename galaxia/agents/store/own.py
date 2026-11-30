"""The agent layer's own folder of Galaxia's home, <galaxia home>/agent_layer/ (DESIGN.md, "The end", step 13):

    agent.db             its database (store.py): the sessions it started, folders, watches, the state follower's
                         snapshot, ... -- each table declared by the module that keeps it
    gatherer_agent.md    the home's own instructions for a coordinator agent, where the reader wrote some
                         (galaxia/agents/coordination/coordination.py's `instructions`)
    logs/<session>.log   what each session's process printed (galaxia/agents/runtime/sessions.py's `log_path`)
    bin/ag               ag as the agent layer runs it, first on each agent's PATH (galaxia/agents/runtime/launch.py's
                         `ag_folder`)

The rest of Galaxia's home is the application's (its server's galaxia_home.py), which never opens this folder: it
reaches the agent layer through AgentAPI alone (tests/test_layers.py) -- and ag's, <galaxia home>/ag/ (home.py), whose
files the agent layer reads and ag writes."""

import os
from typing import Optional

from galaxia.agents.store import home

FOLDER = "agent_layer"                  # the agent layer's own folder of Galaxia's home
DATABASE = "agent.db"
INSTRUCTIONS = "gatherer_agent.md"
LOGS = "logs"
BIN = "bin"


def folder(root: Optional[str] = None) -> str:
    """The agent layer's own folder of Galaxia's home `root` (None: the one it keeps to: home.GALAXIA)."""
    return os.path.join(root or home.GALAXIA, FOLDER)


def database() -> str:
    return os.path.join(folder(), DATABASE)


def instructions_file() -> str:
    return os.path.join(folder(), INSTRUCTIONS)


def log_file(session_id: str) -> str:
    return os.path.join(folder(), LOGS, f"{session_id}.log")


def bin_folder() -> str:
    return os.path.join(folder(), BIN)
