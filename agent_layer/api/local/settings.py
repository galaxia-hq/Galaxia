"""Settings and identity: config, set_model, whoami, contribute (DESIGN.md, "AgentAPI"), done with today's code until
stage 3 moves it into the agent layer.

ag's settings are its config.toml, ag's file: read as the dashboard's settings.py reads it (`read`), and its model set
by `ag model`, run as the dashboard runs ag for its agents (sessions.py's `ag_command`, `agent_env`).
"""

import subprocess
from typing import Any, Callable, Dict, Optional

from ag_dashboard import settings
from agent_layer.runtime import sessions

from ..errors import Invalid, Refused
from ..types import ModelSet, Version
from .parts import AgentParts
from .today import today_errors


class SettingsCalls:
    parts: AgentParts
    _version: Callable[[], Version]                         # LocalAgentAPI's

    def config(self) -> Dict[str, Any]:
        """config.toml as the page shows it (settings.py's `read`): its text and `version`, and what it says -- the
        model ag's policies call, the policies and pollers there are and those a new gatherer gets, ag's [cli] -- with
        `error`, why it does not parse; `exists` False before ag first ran here."""
        return settings.read()

    def set_model(self, model: str, *, api_base: Optional[str] = None, key_env: Optional[str] = None) -> ModelSet:
        """[policies.llm] set by `ag model`, which makes config.toml if there is none: what ag says the model runs on.
        `api_base` / `key_env` None: left as they are; "": removed. Invalid: no model named. Refused: ag could not be
        run, or would not set it (its words)."""
        model = (model or "").strip()
        if not model:
            raise Invalid("name a model, e.g. claude-code/sonnet or gemini/gemini-3.8-flash")
        arguments = [model]
        for flag, value in (("--api-base", api_base), ("--key-env", key_env)):
            if value is not None:
                arguments += [flag, value.strip()]
        with today_errors():
            command = sessions.ag_command()              # a SessionError: no ag to run
        try:
            done = subprocess.run([*command, "model", *arguments], env=sessions.agent_env(), capture_output=True,
                                  text=True, timeout=60, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as exc:
            raise Refused(f"could not run ag: {exc}") from exc
        if done.returncode != 0:
            raise Refused((done.stderr or done.stdout).strip() or f"ag model exited {done.returncode}")
        return ModelSet(v=self._version(), said=done.stdout.strip())
