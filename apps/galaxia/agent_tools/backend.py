"""The galaxia app's backend: `setup(galaxia)` registers its tools on the `galaxia` object (connect()'s, or a test's
fake); run as its manifest says (`python -m agent_tools.backend`), it serves them until the platform closes the
connection.

    apps_list, apps_help, apps_mine, apps_call, platform_ls     the apps themselves, and the list (tools.py)
    actors_folders, actors_save, actors_unsave, actors_move,    `galaxia actors`' list operations, as the command asks
    actors_folder, actors_alone                                 them (tools.py's LIST_OPS)

Each asks the platform for the agent whose call it answers, by the call's id (caller.call): what it may use, reach and
file is the platform's to say, never this app's. A refusal of the platform's is the call's error, in its words."""
from galaxia_app import connect, system

from . import tools


def setup(galaxia) -> None:
    """The tools' handlers, registered on `galaxia`."""
    for name, answer in tools.HANDLERS.items():
        galaxia.tools.handle(name, _bound(answer))


def _bound(answer):
    def handle(here, args, caller):
        return answer(system.at(here), dict(args or {}), caller)
    return handle


def main() -> None:
    galaxia = connect()
    setup(galaxia)
    galaxia.run()


if __name__ == "__main__":
    main()
