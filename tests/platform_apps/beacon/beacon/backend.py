"""Beacon's backend (its app.toml says what it is for): each command run as the user picks it, given what it was picked
on -- its count in the top bar (status.set), a badge on the actor it was picked on (badges.set), what it was picked on
told its panels (panels.tell) for the browser tests to read."""

from galaxia_app import connect
from galaxia_interface.errors import NotFound

state = {"tidied": 0}


def setup(galaxia):
    def tell(message, group=None):
        for inst in galaxia.instances.list():
            if group is None or inst.get("gatherer") == group:
                galaxia.at(inst).panels.tell(message)

    @galaxia.commands.handle("tidy")
    def tidy(target):
        state["tidied"] += 1
        galaxia.status.set("kept", text=f"tidied {state['tidied']}", tip=f"last on {target['point']}")
        tell({"command": "tidy", "target": target})
        return {"tidied": state["tidied"]}

    @galaxia.commands.handle("note_actor")
    def note_actor(target):
        mine = [i for i in galaxia.instances.list() if i.get("gatherer") == target["group"]]
        if not mine:
            raise NotFound(f"open Beacon in {target['group']} first")
        galaxia.at(mine[0]).badges.set("noted", target["channel"], value="noted", tip="Beacon noted it")
        tell({"command": "note_actor", "target": target})
        return {"noted": target["channel"]}

    @galaxia.commands.handle("note_task")
    def note_task(target):
        tell({"command": "note_task", "target": target}, target["group"])
        return {"noted": target["task"]}

    @galaxia.commands.handle("count_tab")
    def count_tab(target):
        galaxia.status.set("kept", text=f"tab: {len(target['actors'])} actors, {len(target['panels'])} panels")
        tell({"command": "count_tab", "target": target})
        return None

    @galaxia.commands.handle("panel_info")
    def panel_info(target):
        galaxia.at({"id": target["instance"], "gatherer": target["group"]}).panels.tell(
            {"command": "panel_info", "target": target})
        return None


if __name__ == "__main__":
    g = connect()
    setup(g)
    g.run()
