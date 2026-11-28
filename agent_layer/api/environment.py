"""What ties a process to an agent the agent layer runs, in its environment: for a program of the application's that
starts a process of its own from inside an agent's shell (`galaxia restart`), to leave out.

    ACTOR_VAR, PLATFORM_VAR    who the agent is (the id the agent layer started it under) and where the platform that
                                delivers its messages listens: set in every agent's (`ag actors` and `agapps` read them)
    OLD_PLATFORM_VAR            PLATFORM_VAR's name before the platform was named so, in the agents started before
    without_agent(environ)      an environment less what ties it to an agent

Standard library only, but for `without_agent`, which asks the runtime.
"""

from typing import Dict, Optional

ACTOR_VAR, PLATFORM_VAR = "AG_ACTOR", "AG_PLATFORM"
#: Set in the agents started before the platform was named so, left out with the rest (to remove after the next
#: restart, every agent started again: DESIGN.md, "The rename").
OLD_PLATFORM_VAR = "AG_DASHBOARD"


def without_agent(environ: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """`environ` (None: this process's) less what ties it to an agent: its harness's session variables, an API pointed
    at a hook server ag started (as the runtime makes an agent's: sessions.py's `agent_env`, which also names the home
    ag's), and ACTOR_VAR, PLATFORM_VAR and OLD_PLATFORM_VAR."""
    from agent_layer.runtime import sessions          # the runtime's: asked here, this module standard library only
    env = sessions.agent_env(environ)
    for name in (ACTOR_VAR, PLATFORM_VAR, OLD_PLATFORM_VAR):
        env.pop(name, None)
    return env
