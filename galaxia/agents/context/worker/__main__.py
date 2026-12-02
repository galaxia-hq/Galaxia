"""FORWARDER, for one release (step 22.2): the package's doc. `python -m galaxia.agents.context.worker [--factory
module:attr] [--path DIR ...]`: the lines of before on stdin, answered on stdout -- which carries the answers alone:
anything else written to it (a print in a policy) goes to stderr."""

import os
import sys
from typing import List, Optional


def main(argv: Optional[List[str]] = None) -> int:
    out = os.fdopen(os.dup(sys.stdout.fileno()), "wb")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    sys.stdout = sys.stderr
    from galaxia.agents.context.legacy import serve_stdio, server
    from galaxia.agents.context.service import _factory
    from galaxia.utils.logstamp import stamped
    stamped(stdout=False)
    factory, _ = _factory(list(sys.argv[1:] if argv is None else argv))
    return serve_stdio(server(factory, environment=False), sys.stdin.buffer, out)    # (its router's environment)


if __name__ == "__main__":
    sys.exit(main())
