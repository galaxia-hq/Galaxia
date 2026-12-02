"""FORWARDER, for one release (step 22.2): the context server of before step 22.2 was this module, run by the supervisor
as `python -P -m galaxia.agents.context.server --home H` -- a spec a supervisor keeps, and starts again by, until the
declared context service (galaxia/agents/context/service.py) takes its place: the agent service's start does
(core/services' `ensure` replaces a process of its name not started from its declaration), and so does `galaxia restart
--context`. Started by that old spec meanwhile, it serves the home's context socket in this one process -- the
request protocol's frames and the JSON lines of before both (legacy.py's `serve_alone`) -- so no call goes unmanaged.
Nothing imports it; deleted once no supervisor holds the old spec."""

import argparse
import os
import sys
from typing import List, Optional


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m galaxia.agents.context.server")
    ap.add_argument("--home", required=True, help="Galaxia's home")
    a = ap.parse_args(argv)
    home = os.path.abspath(os.path.expanduser(a.home))
    os.environ["GALAXIA_HOME"] = home
    from galaxia.agents.context.legacy import serve_alone
    from galaxia.core import home as homes
    homes.run(home, make=True)
    return serve_alone(home, homes.context_socket(home))


if __name__ == "__main__":
    sys.exit(main())
