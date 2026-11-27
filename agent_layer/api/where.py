"""The home the agent layer keeps to in this process -- AG_HOME's, else ~/.ag, or the one it was pointed at (`galaxia
--home`, a test's home) -- and how ag names what is in it: shared code, which the application runs in its own process
(DESIGN.md, "The boundary"). The application keeps its own data under that home, in a folder of its own
(application_layer/server/galaxia_home.py), and starts the home's daemon on it (client.py's `chosen`).

    home()           the home's folder
    point_at(home)   the agent layer of this process kept to `home` from now on; the home it kept to before
    group_key(name)  a group's name as ag keys it -- its folder's, its unsafe characters `_` -- which a change the agent
                     layer rings (a Ring) names it by
    reading()        this process told ag it reads the home's databases, as a dashboard does: never opening them as ag
                     does, so that moving one to a newer layout does not wait for it (ag's migrate.reader)
"""

import os

from home_kit import home as _home


def home() -> str:
    return _home.HOME


def point_at(home: str) -> str:
    before = _home.HOME
    _home.HOME = os.path.abspath(os.path.expanduser(home))
    return before


def group_key(name: str) -> str:
    return os.path.basename(_home.gatherer_dir(name or ""))


def reading() -> str:
    """This process said to ag to be a reader of the home's databases -- one that never opens them as ag does
    (schema.connect), reading them through their views, which a database moved to a newer layout keeps -- so that
    ag's move of one to stays does not wait for it, as it waits for an older ag that has it open. The server and the
    agent daemon say so as each starts; it holds until the process ends. The file that says it (ag's
    <home>/readers/<pid>)."""
    from ag.ag_harness.store import migrate
    return migrate.reader(home())
