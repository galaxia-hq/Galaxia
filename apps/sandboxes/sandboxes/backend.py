"""Sandboxes' backend: `setup(galaxia)` registers its panel's requests and its command; run as its manifest says
(`python -m sandboxes.backend`), it serves them until the platform closes the connection.

    GET  state            {machines, jobs}: every machine Galaxia reaches, what the app knows of those it added, its
                          jobs (sandboxes.py's Sandboxes.state)
    POST add {...}        a machine added: a job (its id and steps; followed by `state`)
    POST answer {job, choice, folder?}   the user's answer to what a job asks (a folder there already: into it,
                          another, or no copy)
    POST remove {name}    one the app added taken off: a job
    POST run {group, task | actor, machine, folder, replace?}   a task's commands run there: a job
    POST back {group, instance}   a task's executor window closed: its commands on this Mac again

    command run_on_machine   (the task's menu in the list: the point `task`) -> {link}: the panel's place for that
                             task, which the list opens -- the panel shown over the screen, the task picked

What it asks of Galaxia (GalaxiaCalls): machines.list, add, remove (`machines`); apps.list's instances of a group
(`home`); apps.open, apps.close, tree.move, tree.task (`organize`); apps.place (`manage_apps`)."""
from typing import Any, Dict, List, Optional

from galaxia_app import Invalid, connect, system

from .kept import Kept
from .runner import Runner
from .sandboxes import Sandboxes, task_link


class GalaxiaCalls:
    """What Sandboxes asks of Galaxia, over the app's own `galaxia` (the system tier's calls its first party own)."""

    def __init__(self, galaxia: Any):
        self.g = galaxia
        self.s = system.of(galaxia)

    def machines_list(self) -> List[Dict[str, Any]]:
        return list(self.g.machines.list() or [])

    def machines_add(self, name: str, reach: List[str], home: Optional[str]) -> Dict[str, Any]:
        return self.g.machines.add(name, reach, home)

    def machines_remove(self, name: str) -> None:
        self.g.machines.remove(name)

    def apps_place(self, app: str, machine: str) -> Dict[str, Any]:
        return self.s.apps.place(app, machine)

    def apps_instances(self, group: str) -> List[Dict[str, Any]]:
        return list((self.s.apps.list(group=group) or {}).get("instances") or [])

    def apps_open(self, app: str, group: str, folder: str, machine: Optional[str]) -> Dict[str, Any]:
        return self.s.apps.open(app, group, folder=folder, machine=machine)

    def apps_close(self, group: str, id: str) -> None:
        self.s.apps.close(group, id)

    def tree_move(self, to: str, items: List[str], group: str) -> Dict[str, Any]:
        return self.s.tree.move(to, items=items, group=group)

    def tree_task(self, group: str, items: List[str]) -> Dict[str, Any]:
        return self.s.tree.task(group, items)


def setup(galaxia: Any, calls: Any = None, runner: Any = None) -> Sandboxes:
    """Sandboxes' handlers, registered on `galaxia` -> what does the work. `calls`, `runner`: a test's own."""
    box = Sandboxes(calls or GalaxiaCalls(galaxia), runner or Runner(), Kept(galaxia.data.folder()))

    @galaxia.requests.get("state")
    def state(here, query):
        return box.state()

    @galaxia.requests.post("add")
    def add(here, body):
        return box.add(_body(body))

    @galaxia.requests.post("answer")
    def answer(here, body):
        return box.answer(_body(body))

    @galaxia.requests.post("remove")
    def remove(here, body):
        return box.remove(str(_body(body).get("name") or ""))

    @galaxia.requests.post("run")
    def run_here(here, body):
        return box.run_here(_body(body))

    @galaxia.requests.post("back")
    def back(here, body):
        b = _body(body)
        box.back_here(str(b.get("group") or ""), str(b.get("instance") or ""))
        return {}

    @galaxia.commands.handle("run_on_machine")
    def run_on_machine(target):
        group, task = str(target.get("group") or ""), str(target.get("task") or "")
        if not group or not task:
            raise Invalid("which task: {group, task}")
        return {"link": task_link(group, task)}

    return box


def _body(body: Any) -> Dict[str, Any]:
    if not isinstance(body, dict):
        raise Invalid("a JSON object")
    return body


def main() -> None:
    galaxia = connect()
    setup(galaxia)
    galaxia.run()


if __name__ == "__main__":
    main()
