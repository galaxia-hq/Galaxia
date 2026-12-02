"""The relay's old place, for one release (step 22.5a): the relay is galaxia/agents/execution/model_calls/relay.py.

A supervisor that ran a relay before the update holds its spec of before, `python -m
galaxia.agents.context.hook_server.hook_server ...`, and starts it again by it should it end before `galaxia restart
--hooks` declares it anew; and an agent service of before, still running while the update builds the page, starts a
new relay by that module. Both run this, which runs the relay. Nothing imports it (tests/test_layers.py, FORWARDERS).
"""

import sys

from galaxia.agents.execution.model_calls.relay import main

if __name__ == "__main__":
    sys.exit(main())
