"""An agent's history built again, asked (AgentAPI's `build`): the context code's `build` -- the group's policy run, its
LLM calls and plugins, the agent named as its channel property -- of the home's context server, where the agent service
runs one (server.py: under the supervisor), else as `ag home build` in a process of its own: an ordinary build, in ag's
background worker, adopted at the agent's next user message -- once it has BUILD_MESSAGES user messages since its last.

    build(group, agent)   what ag says came of it: {started}, {running}, {few}, {failed} or {}; BuildError: no agent
                          named, ag not reached
"""

import json
import subprocess
from typing import Any, Dict

from galaxia.agents.runtime import sessions
from galaxia.agents.model.agent import GroupId
from galaxia.core import home

# (In the runtime, beside jobs.py's `ag home complete`, since step 20c's phase 6: the context part imports none of the
# runtime -- step 21's rule -- which reads its settings of the context's settings package.)

#: The user messages an agent needs since its last build before one is made: fewer, and they and their answers stay
#: its running task as they are.
BUILD_MESSAGES = 10


class BuildError(ValueError):
    """A build not asked: why."""


def build(group: GroupId, agent: str) -> Dict[str, Any]:
    if not agent:
        raise BuildError("which actor's history to build")
    from galaxia.agents.context import client as context
    try:
        answer = context.ask({"op": "build", "gatherer": group, "properties": {"channel": agent},
                              "min_messages": BUILD_MESSAGES}, home.GALAXIA)
    except context.ContextUnreachable as exc:
        raise BuildError(f"could not ask the context server: {exc}") from None
    if answer is not None:
        if answer.get("error"):
            raise BuildError(str(answer["error"]))
        return answer
    try:
        done = subprocess.run([*sessions.home_command(), "build", group, "--properties",
                               json.dumps({"channel": agent}), "--min-messages", str(BUILD_MESSAGES)],
                              env=sessions.agent_env(), capture_output=True,
                              text=True, timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, sessions.SessionError) as exc:
        raise BuildError(f"could not run ag: {exc}") from None
    try:
        return json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise BuildError((done.stderr or done.stdout).strip()[-300:] or f"ag home build exited {done.returncode}") from None
