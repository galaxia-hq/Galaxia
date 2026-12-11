"""Planned promotion of a registered client's existing full database copy."""

import json
import os
import uuid
from contextlib import closing
from pathlib import Path
from typing import Any

from galaxia.core import home as homes, services
from galaxia.core.clients import supervisor as sv
from galaxia.core.db import client, copy, server_move, write_gate
from galaxia.core.machines import endpoints, kinds, remote, runner, servers, service, store
from . import server, supervised


def build() -> str:
    from galaxia.core.machines import client

    checkout = servers.checkout()
    path = Path(checkout, client.COMMIT_FILE)
    revision = path.read_text(encoding="utf-8").strip() if path.exists() else servers.commit_of(checkout)
    if not revision:
        raise ValueError("the Galaxia build revision is unavailable")
    return revision


def former_address(home: str, plan: dict[str, Any]) -> dict[str, Any]:
    """The destination uses a machine it can reach to reconnect the former authority."""
    matches = [entry for entry in store.load(home)
               if entry["home"] == plan["source_home"] and not store.dialed(entry) and not store.instance(entry)]
    if len(matches) != 1:
        raise ValueError("configure one machine on the destination that reaches the current server's client home")
    address = matches[0]
    return {"name": plan["former_copy"], "machine": address["name"], "link": plan["former_copy"],
            "copy": plan["former_copy"], "home": address["home"], "reach": address["reach"],
            "code": plan["source_code"], "scope": "whole", "authority": True}


def on_client(home: str, action: str, plan: dict[str, Any]) -> dict[str, Any]:
    """Run beside the registered client, keeping the client supervisor alive."""
    if build() != plan["build"]:
        raise ValueError("update the source and destination to the same Galaxia build before moving")
    folder = os.path.realpath(homes.data(home))
    if folder == home or homes.home_id(home) != plan["destination_copy"]:
        raise ValueError("the destination is a different Galaxia client")
    move = plan["move"]
    if action == "stage":
        if not sv.running(home):
            raise ValueError("start the destination client before preparing the move")
        former = former_address(home, plan)
        plan = dict(plan, former=former)
        staged = remote.stage_replica_routes(home, move, plan["source"], remote.move_replicas(plan),
                                             existing_copy=plan["destination_copy"], build=plan["build"])
        if staged["problems"]:
            raise ValueError("replica routes could not be staged: " + ", ".join(
                f"{name}: {why}" for name, why in staged["problems"].items()))
        return {"destination": folder, "former": former, "acknowledged": staged["replicas"]}
    if folder != plan["destination"]:
        raise ValueError("the prepared move belongs to a different data folder")
    if action == "positions":
        return copy.standby_positions(folder)
    if action != "promote":
        raise ValueError(f"unknown client move action {action}")
    remote.check_replica_routes(folder, move, plan["acknowledged"])
    if write_gate.read_state(folder) != ("open", move):
        with write_gate.connect(folder, socket=write_gate.upstream_export_socket(folder)) as source:
            if source.call("target", {"move": move}) != plan["destination_copy"]:
                raise ValueError("the old authority is fenced for a different destination")
            if not server_move.caught_up(folder, source.call("checkpoints", {"move": move})):
                raise ValueError("the destination copy has not applied the frozen positions")
            # Normal replicas run their copy under the client. A former authority
            # already runs it in its data supervisor. Stop only the copy process.
            for owner in (home, folder):
                if sv.running(owner):
                    with closing(sv.connect(owner)) as client:
                        services.stop(copy.declared(), client)
            former = plan["former"]
            server_move.promote(source, folder, move, former=(former["copy"], former["home"]))
    endpoints.release_outgoing_data(folder)
    # The old replica link can still be open until the former writer
    # finishes the handoff. Its listener will only unlink its own inode.
    for path in (homes.upstream_db_socket(folder), homes.upstream_log_socket(folder)):
        Path(path).unlink(missing_ok=True)
    remote.install_replica_routes(folder, move, replace=True)
    if not server.ensure(folder):
        raise server.ServerError("the promoted client's data supervisor did not start")
    return {"destination": folder}


def _call(target: dict[str, Any], action: str, plan: dict[str, Any]) -> dict[str, Any]:
    operation = remote.Remote(plan["source"])
    transport = kinds.transport_of(target["reach"])
    command = (
        "import json,sys; from galaxia.cli.server_clients import on_client; "
        "print(json.dumps(on_client(sys.argv[1],sys.argv[2],json.loads(sys.argv[3]))))"
    )
    result = operation._script(transport, 'set -eu\ncd "$1"\n.venv/bin/python -c "$2" "$3" "$4" "$5"\n',
                               [target["code"], command, target["home"], action, json.dumps(plan)],
                               min(5.0, runner.PROBE_WAIT) if action == "positions" else servers.START_WAIT)
    answer = remote._json_line(result) if result.ok else None
    if answer is None:
        raise server.ServerError(f"the destination could not {action}: {servers._said(result)}")
    return answer


def _plan_for(folder: str, name: str) -> dict[str, Any]:
    plan = write_gate.client_plan(folder)
    if not plan or plan["target"] != name:
        raise server.ServerError("prepare this client's move first")
    phase, move = write_gate.read_state(folder)
    if (phase, move) != ("open", plan["prior"]) and not (
            phase in ("paused", "fenced") and move == plan["move"]):
        raise server.ServerError("the move belongs to a previous authority")
    return plan


def prepare(home: str, folder: str, name: str) -> None:
    home = os.path.realpath(home)
    with server._switch_lock(folder):
        if home == folder or os.path.realpath(homes.data(home)) != folder:
            raise server.ServerError("prepare the move from a client on the current server's machine")
        phase, prior = write_gate.read_state(folder)
        if phase != "open" or not homes.is_server(folder):
            raise server.ServerError("the current server is held by another move")
        roster = remote.move_roster(folder)
        target = roster["instances"].get(name)
        if not target or roster["copies"].get(target["copy"], {}).get("scope") != "whole":
            raise server.ServerError("the destination must be a registered client with a full copy")
        registrations = list(roster["instances"].values())
        copies = roster["copies"]
        links = {entry["name"]: entry for entry in roster["links"]}
        if (len(registrations) != len(copies) or len(registrations) != len(links)
                or {entry["copy"] for entry in registrations} != set(copies)
                or {entry["link"] for entry in registrations} != set(links)
                or any(entry["scope"] != copies[entry["copy"]]["scope"]
                       or (entry["home"], entry["reach"]) != (links[entry["link"]]["home"], links[entry["link"]]["reach"])
                       for entry in registrations)):
            raise server.ServerError("every registered replica must have a route before moving")
        old = write_gate.client_plan(folder)
        if old and old.get("prior") == prior and old.get("roster") == roster:
            if old["target"] != name:
                raise server.ServerError("another client's move is already prepared")
            return
        move = uuid.uuid4().hex
        plan = {"move": move, "target": name, "prior": prior, "source": folder, "source_home": home,
                "source_code": servers.checkout(), "destination_copy": target["copy"],
                "former_copy": homes.home_id(home), "roster": roster, "build": build()}
        plan.update(_call(target, "stage", plan))
        with write_gate.connect(folder) as source:
            source.call("prepare_client", {"plan": plan})


def status(folder: str, name: str) -> dict[str, Any]:
    plan = _plan_for(folder, name)
    phase, move = write_gate.read_state(folder)
    if (phase, move) == ("fenced", plan["move"]):
        return {"ready": not plan.get("complete"), "can_resume": False}
    if plan["roster"] != remote.move_roster(folder):
        raise server.ServerError("the registered replicas changed. Prepare this move again.")
    positions = _call(plan["roster"]["instances"][name], "positions", plan)
    return {"ready": positions.keys() == set(copy.FILES) and all(positions.values()),
            "can_resume": (phase, move) == ("paused", plan["move"]), "can_cancel": phase == "open"}


def switch(folder: str, name: str) -> None:
    with server._switch_lock(folder):
        plan = _plan_for(folder, name)
        if plan.get("complete"):
            return
        target = plan["roster"]["instances"][name]
        move = plan["move"]
        if homes.is_server(folder):
            checkpoint = "server-client-frozen.json"
            try:
                saved = json.loads(Path(folder, checkpoint).read_text(encoding="utf-8"))
            except FileNotFoundError:
                saved = {}
            if saved.get("move") == move and write_gate.read_state(folder) == ("fenced", move):
                positions = saved["positions"]
            else:
                with write_gate.connect(folder) as source:
                    positions = server_move.fence_source(source, target["copy"], folder, move,
                                                         lambda: _call(target, "positions", plan))
                write_gate.save_json(folder, checkpoint, {"move": move, "positions": positions})
            _call(target, "promote", plan)
            with server._data_supervisor(folder) as (supervisor, env):
                control = endpoints.data_socket_paths(folder)["control"]
                if not client.wait_for(control, write_gate.HOLD):
                    raise server.ServerError("the new authority has not reconnected the former source")
                for job in [service.server_declared(), supervised.router_declared(), *reversed(supervised.server_declared())]:
                    services.stop(job, supervisor)
                with write_gate.connect(folder, socket=control) as replacement:
                    server_move.reuse_as_copy(folder, replacement, plan["destination"], plan["former"]["copy"],
                                              move, positions)
        if not server.ensure_moved_source(folder):
            raise server.ServerError("the former source's copy could not start")
        write_gate.save_json(folder, write_gate.CLIENT_PLAN, dict(plan, complete=True))


def abort(folder: str, name: str) -> bool:
    """Release a pause or cancel a preparation before fencing."""
    with server._switch_lock(folder):
        plan = _plan_for(folder, name)
        with write_gate.connect(folder) as source:
            if write_gate.read_state(folder) == ("paused", plan["move"]):
                source.call("resume", {"move": plan["move"]})
                return True
            source.call("cancel_client", {"move": plan["move"]})
            return False
