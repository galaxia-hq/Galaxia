"""`galaxia machines`: the machines other than this one (DESIGN.md, "Step 23", 5; galaxia/core/machines), each a
supervisor the home reaches through a link, at run/machines/<name>/supervisor.sock.

    galaxia machines [list] [--json]       each machine: how it is reached now, its reach, its Galaxia folder there
    galaxia machines add NAME [--home DIR] REACH...
                                           a machine listed, a link kept up to it from now on: REACH the command that
                                           runs a Python 3 there, its program to follow (ssh vm python3; ssh vm docker
                                           exec -i sbx-7 python3); DIR its Galaxia folder there (~/.galaxia-node)
    galaxia machines remove NAME           no longer listed: its link closed; what runs there runs on
    galaxia machines watch                 each machine's state, then each change, until Ctrl-C

Through the home's machines service where the home's supervisor runs (the service started if it does not run); where
none runs, machines.json itself, which the service reads as it starts. A machine needs nothing but Python 3.9 or newer
and a user to run as: what runs Galaxia's side there is sent to it (galaxia/core/machines/bundle.py).
"""

import argparse
import json
import os
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from galaxia.core import home as homes
from galaxia.core.machines import store


def say(text: str) -> None:
    print(f"galaxia: {text}", file=sys.stderr, flush=True)


def _home() -> str:
    return homes.galaxia_home()                      # (GALAXIA_HOME, as `galaxia --home DIR` sets it; else ~/.galaxia)


def service(home: str, start: bool = True) -> Optional[Any]:
    """A client of the home's machines service -- started through the supervisor where it does not run (`start`) --
    or None: no supervisor runs."""
    from galaxia.core import services
    from galaxia.core.clients import supervisor as sv
    from galaxia.core.machines import machines_client, service as machines
    from galaxia.utils import rpc
    if sv.running(home) is None:
        return None
    path = homes.machines_socket(home)
    if rpc.ping(path, 1.0) is None:
        if not start:
            return None
        from . import supervised
        owner = sv.connect(home)
        try:
            got = services.ensure(machines.declared(), home, owner, supervised._env(home))
        finally:
            owner.close()
        if not got.answers:
            raise RuntimeError(got.said)
    return machines_client.connect(path, name="galaxia machines")


def _when(t: Optional[float]) -> str:
    if not t:
        return "-"
    return time.strftime("%H:%M:%S" if time.time() - t < 86400 else "%Y-%m-%d %H:%M", time.localtime(t))


def _said(state: Optional[Dict[str, Any]]) -> str:
    if state is None:
        return "(the machines service does not run)"
    out = f"{state['state']} since {_when(state.get('since'))}"
    if state.get("state") == "reachable" and state.get("pid"):
        out += f" (its supervisor pid {state['pid']})"
    if state.get("why") and state.get("state") != "reachable":
        out += f": {state['why']}"
    return out


def listed(home: str, as_json: bool = False) -> int:
    from galaxia.core.machines import store
    client = service(home, start=False)
    states: Dict[str, Dict[str, Any]] = {}
    try:
        entries = client.list() if client is not None else store.load(home)
        if client is not None:
            states = {s["name"]: dict(s) for s in client.state()}
    finally:
        if client is not None:
            client.rpc.close()
    if as_json:
        print(json.dumps([dict(e, link=states.get(e["name"])) for e in entries], indent=1))
        return 0
    if not entries:
        print("no machine but this one (galaxia machines add NAME REACH...)")
        return 0
    for e in entries:
        print(f"{e['name']}: {_said(states.get(e['name']) if client is not None else None)}\n"
              f"    reach {' '.join(e['reach'])}; its Galaxia folder there {e['home']}\n"
              f"    its supervisor here: {homes.machine_socket(home, e['name'])}")
    return 0


def add(home: str, name: str, reach: List[str], there: str) -> int:
    from galaxia.core.machines import store
    from galaxia.utils import rpc
    try:
        store.check(name, reach, there)
    except ValueError as exc:
        say(str(exc))
        return 1
    client = service(home)
    if client is None:
        try:
            store.add(home, name, reach, there)
        except ValueError as exc:
            say(str(exc))
            return 1
        say(f"{name} listed in {homes.machines_file(home)}: its link is made once the home runs (galaxia start)")
        return 0
    try:
        client.add(name, reach, there)
        end = time.time() + 30.0
        state = client.state(name)[0]
        while state["state"] == "connecting" and time.time() < end:
            time.sleep(0.2)
            state = client.state(name)[0]
    except rpc.Error as exc:
        say(exc.message)
        return 1
    finally:
        client.rpc.close()
    say(f"{name} added: {_said(dict(state))}" + ("" if state["state"] == "reachable" else
                                                   " -- kept, and tried again (galaxia machines watch)"))
    return 0 if state["state"] == "reachable" else 1


def remove(home: str, name: str) -> int:
    from galaxia.core.machines import store
    client = service(home, start=False)
    if client is None:
        gone = store.remove(home, name)
    else:
        try:
            gone = client.remove(name)
        finally:
            client.rpc.close()
    if not gone:
        say(f"no machine {name} is listed")
        return 1
    say(f"{name} removed: its link closed; what runs there runs on")
    return 0


def watch(home: str) -> int:
    client = service(home)
    if client is None:
        say("no supervisor runs for this home (galaxia start)")
        return 1
    try:
        for state in client.watch():
            print(f"{_when(time.time())} {state['name']}: {_said(dict(state))}", flush=True)
    except KeyboardInterrupt:
        return 0
    finally:
        client.rpc.close()
    return 0


ADD_USAGE = "galaxia machines add NAME [--home DIR] [--] REACH..."


def _add_args(words: List[str]) -> Tuple[str, str, List[str]]:
    """(NAME, DIR, REACH) of `galaxia machines add`'s words: its own options before the reach, whose words are its own
    (`docker exec -i ...`). ValueError: not so."""
    if not words or words[0].startswith("-"):
        raise ValueError(f"usage: {ADD_USAGE}")
    name, there, rest = words[0], store.DEFAULT_HOME, words[1:]
    while rest and (rest[0] == "--home" or rest[0].startswith("--home=")):
        if rest[0] == "--home":
            if len(rest) < 2:
                raise ValueError("--home: its Galaxia folder there")
            there, rest = rest[1], rest[2:]
        else:
            there, rest = rest[0].split("=", 1)[1], rest[1:]
    if rest[:1] == ["--"]:
        rest = rest[1:]
    if not rest:
        raise ValueError(f"usage: {ADD_USAGE} (REACH: the command that runs a Python 3 there, as ssh vm python3)")
    return name, there, rest


def main(argv: List[str]) -> int:
    words = list(argv) or ["list"]
    home = _home()
    try:
        if words[0] == "add" and not any(w in ("-h", "--help") for w in words[1:2]):
            name, there, reach = _add_args(words[1:])
            return add(home, name, reach, there)
        ap = argparse.ArgumentParser(prog="galaxia machines", description="The machines other than this one, each "
                                     "reached through a link (DESIGN.md, Step 23).")
        sub = ap.add_subparsers(dest="command")
        shown = sub.add_parser("list", help="each machine, and how it is reached now")
        shown.add_argument("--json", action="store_true")
        sub.add_parser("add", help="a machine listed, and a link kept up to it", usage=ADD_USAGE,
                       description="REACH: the command that runs a Python 3 there, its program to follow (ssh vm "
                                   "python3); DIR: its Galaxia folder there (default ~/.galaxia-node)")
        removed = sub.add_parser("remove", help="a machine no longer listed")
        removed.add_argument("name")
        sub.add_parser("watch", help="each machine's state as it changes")
        args = ap.parse_args(words)
        if args.command == "remove":
            return remove(home, args.name)
        if args.command == "watch":
            return watch(home)
        return listed(home, getattr(args, "json", False))
    except (RuntimeError, OSError, ValueError) as exc:
        say(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
