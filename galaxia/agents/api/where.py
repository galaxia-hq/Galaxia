"""Galaxia's home, which the agent layer keeps to in this process -- GALAXIA_HOME's, else ~/.galaxia, or the one it was
pointed at (`galaxia --home`, a test's home) -- with ag's home in it, and how ag names what is in it: shared code,
which the application runs in its own process (DESIGN.md, "The boundary"). The application keeps its own data at the
top of Galaxia's home (application_layer/server/galaxia_home.py: the layout), and starts the home's daemon on it
(client.py's `chosen`). AG_HOME and ~/.ag are never read: they are the user's own ag's.

    home()           Galaxia's home: its folder
    ag_home()        ag's home in it, <home>/ag: AG_HOME of every agent Galaxia starts, and what the agent layer reads
                     of ag's files
    point_at(home)   the agent layer of this process kept to Galaxia's home `home` from now on; the home before
    group_key(name)  a group's name as ag keys it -- its folder's, its unsafe characters `_` -- which a change the agent
                     layer rings (a Ring) names it by
    reading()        this process told ag it reads the home's databases, as a platform does: never opening them as ag
                     does, so that moving one to a newer layout does not wait for it (ag's migrate.reader)
    serving(url)     this process named the platform serving ag's home, at `url`, where ag finds it (ag's platform.py:
                     <ag home>/platform.json -- `ag actors`, agapps outside an agent, `ag home merge`'s check)
    stopped(url)     that taken back, as the platform stops
"""

import os
from typing import Optional

from galaxia.core import home as _home


def home() -> str:
    return _home.GALAXIA


def ag_home() -> str:
    return _home.HOME


def point_at(home: str) -> str:
    return _home.point_at(home)


def group_key(name: str) -> str:
    return os.path.basename(_home.group_dir(name or ""))


def reading() -> str:
    """This process said to ag to be a reader of the home's databases -- one that never opens them as ag does
    (schema.connect), reading them through their views, which a database moved to a newer layout keeps -- so that
    ag's move of one to stays does not wait for it, as it waits for an older ag that has it open. The server and the
    agent daemon say so as each starts; it holds until the process ends. The file that says it (ag's
    <ag home>/readers/<pid>)."""
    from galaxia.agents.context.store import migrate
    return migrate.reader(ag_home())


def serving(url: str) -> Optional[str]:
    """This process named the platform serving ag's home at `url` (ag's platform.serving), until it stops (`stopped`)
    or exits: the file that says it, or None where it could not be written."""
    from galaxia.agents.context import platform
    try:
        return platform.serving(url, ag_home())
    except OSError:
        return None


def stopped(url: str) -> None:
    """The platform at `url` in this process no longer named in ag's home (ag's platform.stopped)."""
    from galaxia.agents.context import platform
    platform.stopped(url, ag_home())
