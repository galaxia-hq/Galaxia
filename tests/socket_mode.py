"""The suite with GALAXIA_AGENT_API=socket: each test's platform reaches its agents through the agent layer's daemon
(galaxia/agents/service/process.py), another process. What a test fakes or reads of the agent side in its own process --
a function patched, an environment changed after the daemon started, the agent side's own objects -- is not the
daemon's: such a test, or the rest of it, is skipped then, saying what it reaches. (Reaching the agent side's objects
through galaxia.agents.service.handlers.testing skips a test so by itself.)

    ON                  whether the suite runs in socket mode
    in_process(what)    a test's decorator: skipped in socket mode
    rest_in_process(test, what)
                        the rest of a test skipped in socket mode, what came before it having run
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from galaxia.agents.protocols import agent_client as client  # noqa: E402

ON = os.environ.get(client.ENV, "").strip().lower() == client.SOCKET


def _why(what: str) -> str:
    return f"in socket mode the agent side runs in the daemon's process: {what} in this one is not the daemon's"


def in_process(what: str):
    return unittest.skipIf(ON, _why(what))


def rest_in_process(test: unittest.TestCase, what: str) -> None:
    if ON:
        test.skipTest(_why(what))
