"""Run the context manager's server: JSON lines on stdin, answers on stdout.

    python -m galaxia.agents.context.worker [--factory module:attr] [--path DIR ...]

What every harness starts (galaxia/agents/context/client/ag_client.py, galaxia/agents/context/client/ag_client.ts). Each
group is what its config in the home says (`galaxia.agents.context.home`: ~/.galaxia,
or GALAXIA_HOME); `--factory` names a callable (group) -> a manager instead,
with each `--path` on sys.path.
"""

import argparse
import io
import os
import sys

from .. import home as ag_home
from ..store import paths
from galaxia.agents.context.imports import call, load_factory
from galaxia.utils.logstamp import stamped
from . import Server, log_line, serve


def describe(group: str) -> dict:
    cfg = ag_home.home().group(group)
    return {"policy": cfg.policy, "pollers": cfg.pollers, "config": cfg.path, "database": paths.db_path(group)}


def server_for(factory=None) -> Server:
    """The server: gatherers as the home configures them (or managers from
    `factory`)."""
    make = (lambda group: call(factory, group)) if factory else ag_home.manager
    from galaxia.agents.context.sources import asking
    from galaxia.core import home as homes
    sources = asking.Asker(homes.galaxia_home(), log_line) if os.environ.get("GALAXIA_HOME") else None
    return Server(make, log=log_line, describe=describe, sources=sources)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m galaxia.agents.context.worker")
    ap.add_argument("--factory", help="module:attr, (gatherer) -> a new manager (default: the gatherer's config)")
    ap.add_argument("--path", action="append", default=[], help="put on sys.path first, for --factory")
    a = ap.parse_args(argv)
    # Both directions are UTF-8, as the harness side writes and reads them,
    # whatever the locale: under a latin-1 one, stdin would otherwise turn
    # "café" into "cafÃ©", which would be stored and sent to the model.
    requests = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8")
    # stdout carries the answers alone: anything else written to fd 1 -- a
    # print in a policy or a plugin -- goes to stderr instead.
    out = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8")
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    stamped(stdout=False)                              # its log's lines with their times (the answers go to `out`)
    sys.stdout = sys.stderr
    h = ag_home.home()
    h.ensure()
    for line in h.problems():                          # say what will not work, before a call does
        print(f"context worker: warning: {line}", file=sys.stderr, flush=True)
    print(f"context worker: gatherers from {h.root} (default policy {h.default_policy()})",
          file=sys.stderr, flush=True)
    factory = load_factory(a.factory, a.path) if a.factory else None
    serve(server_for(factory), requests, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
