"""`galaxia client`: this machine a client of a Galaxia server (DESIGN.md, "Step 32", 32.1; galaxia/core/machines/
client.py) -- a Galaxia with no home, for one server: what that server places on this machine runs here, and its page
is shown here through a window.

    galaxia client [list]          each client on this machine: its server, whether it runs, its page
    galaxia client connect SERVER [--as NAME] [--home DIR] [--code DIR] [--there DIR] [--no-window]
                          [--endpoints | --no-endpoints] [REACH...]
                                   this machine a client of the Galaxia home running on SERVER: its folder
                                   (~/.galaxia-clients/SERVER) made, its supervisor started with only its machines
                                   service, SERVER listed there with REACH (the command that runs a Python 3 on it, as
                                   `ssh vm python3` or `gcloud compute ssh --zone Z VM --project P -- python3`: your
                                   own login), the home there (DIR, ~/.galaxia) joined, this machine lent to it (listed
                                   there as NAME, this machine's name by default), and the window onto its page
                                   started -- its address said. Connected again: what runs is kept, what does not is
                                   started (REACH may be left out then)
                                   --endpoints (32.2a): the server's context service and agent API served at
                                   endpoints here, carried over the link -- off unless asked, kept once asked:
                                   until run tokens (32.2b) check who calls, any process of yours here may use them
    galaxia client stop SERVER     the window stopped, this machine taken back from the home there (it lists it no
                                   more; what it ran here ends), the client's supervisor stopped; its folder kept

Its trust, until step 32.2's tokens: the client comes only over the link the user's own login opens (ssh, gcloud):
joining and lending run on the server's machine as that user, through the server's own `galaxia`; the home there
reaches this machine only through that link's way back (0600), while it is lent; nothing listens on a network port.
"""

import argparse
import os
import sys
import time
from typing import Any, List, Optional

from galaxia.core.machines import client as C

REACH_WAIT = 120.0          # seconds its server's machine has to be reachable once listed


def say(text: str) -> None:
    print(f"galaxia: {text}", file=sys.stderr, flush=True)


def listed(under: Optional[str] = None) -> int:
    got = C.clients(under)
    if not got:
        print("no client here (galaxia client connect SERVER REACH...)")
        return 0
    for c in got:
        state = "running" if c["running"] else "stopped"
        page = f", its page {c['page']}/" if c.get("page") else ""
        print(f"{c['server']}: {state} -- listed there as {c.get('as')}{page}\n    its folder {c['folder']}")
    return 0


def _reached(mc: Any, server: str, wait: float = REACH_WAIT) -> Optional[str]:
    """None once `server` is reachable; else why not (its state's words), `wait` s on."""
    end = time.time() + wait
    while True:
        s = dict(mc.state(server)[0])
        if s.get("state") == "reachable":
            return None
        if time.time() >= end:
            words = [str(s.get(k)) for k in ("why", "hint", "said") if s.get(k)]
            return f"{server} is {s.get('state')}" + (f": {' -- '.join(words)}" if words else "")
        time.sleep(0.5)


def _left(server: str) -> int:
    say(f"the client's supervisor still runs, trying again: `galaxia client connect {server}` goes on, "
        f"`galaxia client stop {server}` ends it")
    return 1


def _restart(folder: str, spec: dict) -> None:
    """Process `spec` of the client's supervisor started again: the one of its name before stopped first."""
    from galaxia.core.clients import supervisor as sv
    owner = sv.connect(folder)
    try:
        if any(p["name"] == spec["name"] for p in owner.list()):
            owner.stop(spec["name"], 5)
            owner.wait(spec["name"], 10)
            owner.collect(spec["name"])
        owner.start(spec)
    finally:
        owner.close()


def _stopped(folder: str, name: str) -> None:
    from galaxia.core.clients import supervisor as sv
    owner = sv.connect(folder)
    try:
        if any(p["name"] == name for p in owner.list()):
            owner.stop(name, 5)
            owner.wait(name, 10)
            owner.collect(name)
    finally:
        owner.close()


def connect(server: str, reach: List[str], as_name: Optional[str], home: Optional[str], code: Optional[str],
            there: Optional[str], under: Optional[str] = None, window: bool = True,
            endpoints: Optional[bool] = None) -> int:
    from galaxia.core.clients import supervisor as sv
    from galaxia.core.machines import servers, store
    from galaxia.utils import rpc
    from . import machines, supervised
    try:
        store.check(server, reach or ["python3"])
    except ValueError as exc:
        say(str(exc))
        return 1
    folder = C.folder_of(server, under)
    had = C.mark(folder)
    if os.path.isfile(os.path.join(folder, "log.db")):
        say(f"{folder} is a home, not a client's folder")
        return 1
    os.makedirs(folder, mode=0o700, exist_ok=True)
    named: str = as_name or str((had or {}).get("as") or "") or servers.own_name(folder)
    if sv.running(folder) is None:
        print(f"Starting the client's supervisor in {folder}", flush=True)
        sv.start(folder, env=supervised._env(folder))
    mc = machines.service(folder)                       # (its machines service started where it does not run)
    if mc is None:
        say(f"the client's supervisor did not start in {folder}")
        return 1
    try:
        entry = next((e for e in mc.list() if e["name"] == server), None)
        if entry is None:
            if not reach:
                say(f"how is {server} reached? (galaxia client connect {server} ssh {server} python3)")
                return 1
            mc.add(server, reach, there or C.there_of(named))
            print(f"Listed {server}: {' '.join(reach)}", flush=True)
        elif reach and list(entry["reach"]) != list(reach):
            say(f"{server} is listed here reached by `{' '.join(entry['reach'])}`: galaxia client stop {server}, "
                f"then remove its folder ({folder}) to reach it another way")
            return 1
        print(f"Reaching {server}", flush=True)
        why = _reached(mc, server)
        if why is not None:
            say(why)
            return _left(server)
        kept = {s["machine"]: dict(s) for s in mc.servers()}
    except rpc.Error as exc:
        say(exc.message)
        return 1
    finally:
        mc.rpc.close()
    carry = bool((had or {}).get("endpoints")) if endpoints is None else endpoints
    if server not in kept or (carry and not _sockets(folder, server)):      # (joined before 32.2a: again)
        print(f"Joining the Galaxia home on {server}", flush=True)
        if machines.job(folder, "join", name=server, home=home or (kept.get(server) or {}).get("home"), code=code):
            return _left(server)
    if not (kept.get(server) or {}).get("lent"):
        print(f"Letting the Galaxia home on {server} run apps and agents' commands here, as {named}", flush=True)
        if machines.job(folder, "lend", name=server, named=named):
            return _left(server)
    mc = machines.service(folder)
    if mc is None:
        say(f"the client's supervisor in {folder} has stopped")
        return 1
    try:
        record = next(dict(s) for s in mc.servers() if s["machine"] == server)
    finally:
        mc.rpc.close()
    C.put_mark(folder, server, named, carry)
    if carry:
        if not _sockets(folder, server):
            say(f"the Galaxia home on {server} did not say where its services are (too old a Galaxia there?): "
                f"no endpoints here")
            return _left(server)
        _restart(folder, C.endpoints(folder, server))
        print(f"Its services at endpoints here (until run tokens check who calls, any process of yours here may "
              f"use them): {C.window_folder(folder, server)}/node/run/server/", flush=True)
    else:
        _stopped(folder, C.ENDPOINTS_JOB.format(server))
    if not window:
        print(f"client of {server}, with no window (listed there as {named}; its folder {folder})", flush=True)
        return 0
    owner = sv.connect(folder)
    try:
        job = C.WINDOW_JOB.format(server)
        if any(p["name"] == job for p in owner.list()):
            owner.stop(job, 5)
            owner.wait(job, 10)
            owner.collect(job)
        owner.start(C.window(folder, server, int(record.get("port") or servers.DEFAULT_PORT)))
    finally:
        owner.close()
    page = C.wait_page(folder, server)
    if page is None:
        say(f"the window onto {server}'s page did not start: its log "
            f"{os.path.join(C.window_folder(folder, server), 'window.log')}")
        return 1
    print(f"client of {server}: its page {page}/  (listed there as {named}; its folder {folder})", flush=True)
    return 0


def _sockets(folder: str, server: str) -> dict:
    """(32.2a) The server's services' sockets there, as its join found them (servers.json): {} for none."""
    from galaxia.core.machines import servers
    return dict((servers.Kept(folder).read().get(server) or {}).get("sockets") or {})


def stop(server: str, under: Optional[str] = None) -> int:
    from galaxia.core.clients import supervisor as sv
    from . import machines
    folder = C.folder_of(server, under)
    if C.mark(folder) is None:
        say(f"no client of {server} here")
        return 1
    if sv.running(folder) is None:
        print(f"the client of {server} is stopped already")
        return 0
    owner = sv.connect(folder)
    try:
        job = C.WINDOW_JOB.format(server)
        if any(p["name"] == job for p in owner.list()):
            owner.stop(job, 5)
            owner.wait(job, 10)
            owner.collect(job)
    finally:
        owner.close()
    mc = machines.service(folder, start=False)
    lent = False
    if mc is not None:
        try:
            lent = any(s["machine"] == server and s.get("lent") for s in mc.servers())
        finally:
            mc.rpc.close()
    code = 0
    if lent:
        print(f"Taking this machine back from the Galaxia home on {server}", flush=True)
        code = machines.job(folder, "unlend", name=server)
    owner = sv.connect(folder)
    try:
        owner.shutdown()
    finally:
        owner.close()
    end = time.time() + 15
    while sv.running(folder) is not None and time.time() < end:
        time.sleep(0.2)
    print(f"the client of {server} stopped; its folder kept: {folder}")
    return code


def main(argv: List[str]) -> int:
    words = list(argv) or ["list"]
    if words[0] == "connect" and len(words) > 1 and not words[1].startswith("-"):
        # (REACH is the rest, as `galaxia machines add`'s: its own words, flags and all)
        ap = argparse.ArgumentParser(prog="galaxia client connect")
        ap.add_argument("server")
        ap.add_argument("--as", dest="as_name", default=None, help="this machine's name there (its own by default)")
        ap.add_argument("--home", default=None, help="the Galaxia home there (~/.galaxia)")
        ap.add_argument("--code", default=None, help="Galaxia's folder there, where its home's own galaxia says none")
        ap.add_argument("--there", default=None, help="this client's Galaxia folder there (~/.galaxia-node-<as>)")
        ap.add_argument("--no-window", action="store_true", help="no window onto its page here: only what the "
                        "server places here runs (a client nobody looks at: a container)")
        ap.add_argument("--endpoints", dest="endpoints", action="store_true", default=None,
                        help="the server's context service and agent API at endpoints here (step 32.2a; any process "
                             "of yours here may use them until run tokens check who calls), kept from then on")
        ap.add_argument("--no-endpoints", dest="endpoints", action="store_false", help="none (the default)")
        mine, reach = _split(words[1:])
        args = ap.parse_args(mine)
        return connect(args.server, reach, args.as_name, args.home, args.code, args.there, window=not args.no_window,
                       endpoints=args.endpoints)
    ap = argparse.ArgumentParser(prog="galaxia client", description="This machine a client of a Galaxia server "
                                 "(DESIGN.md, Step 32).")
    sub = ap.add_subparsers(dest="command")
    sub.add_parser("list", help="each client here")
    sub.add_parser("connect", help="this machine a client of the home on SERVER: connect SERVER [options] REACH...")
    stopped = sub.add_parser("stop", help="a client stopped, this machine taken back from its server")
    stopped.add_argument("server")
    args = ap.parse_args(words)
    if args.command == "stop":
        return stop(args.server)
    if args.command == "connect":
        say("connect SERVER [--as NAME] [--home DIR] [--code DIR] [--there DIR] REACH...")
        return 1
    return listed()


def _split(words: List[str]) -> "tuple[List[str], List[str]]":
    """The server and connect's own options, then REACH: its words, from the first that is not one of them."""
    mine = [words[0]]
    i = 1
    while i < len(words):
        w = words[i]
        name = w.split("=", 1)[0]
        if name in ("--no-window", "--endpoints", "--no-endpoints"):
            mine.append(w)
            i += 1
            continue
        if name in ("--as", "--home", "--code", "--there"):
            if "=" in w:
                mine.append(w)
                i += 1
            else:
                mine += words[i:i + 2]
                i += 2
            continue
        if w == "--":
            i += 1
        break
    return mine, words[i:]


__all__ = ["main", "connect", "stop", "listed"]
