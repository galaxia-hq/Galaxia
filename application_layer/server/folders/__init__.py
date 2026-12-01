"""The list's folders: the platform's own (DESIGN.md, "Folders out"). How the user sees and organises agents -- folders
in a group, folders of groups, a group placed in another's folder, the part of the list each coordinator agent is over
-- with no tie to the agent layer, which keeps only which agents share context (groups) and whom a coordinator agent
coordinates (scopes): the platform makes each coordinator agent's scope of its folders, and sets it through AgentAPI
after every change.

    kept.py          THE ONE ADAPTER: where the folders are kept until step 21's home move -- the log's records, the
                     agent layer's database's tables -- read and written there (deleted at step 21)
    in_groups.py     the folders in a group, and the actors in them; a folder closed, its agents stopped through AgentAPI
    of_groups.py     the folders of groups
    tree.py          the tree: nodes, paths, labels -- and each node's scope
    coordinators.py  which coordinator agent is over which node, starting one, and the scopes set (`follow`)
    groups.py        changes of groups as the list makes them: AgentAPI's moves, merges and splits, the folders after
    calls.py         the Sidebar's organize calls (the system tier's groups.*, folders.*) and their routes
    actors.py        what `galaxia actors folders | folder | move | save | unsave | alone` asks, and the folders in the answers
                     of the rest; platform_ls
    manage.py        what `galaxia groups` asks
    home.py          the folders' part of the home the page reads

Every change is made whole (`changing`): a home read that overlapped one reads again (server.py's `read_home`, by
`changes`)."""

import contextlib
import threading

_changes = 0
_lock = threading.Lock()
_one = threading.RLock()        # one change of the folders at a time


def changes() -> int:
    """How many changes of the folders have begun or ended in this process: a read whose count moved overlapped one."""
    return _changes


def _bump() -> None:
    global _changes
    with _lock:
        _changes += 1


@contextlib.contextmanager
def changing():
    """One change of the folders, made whole: one at a time, counted as it begins and as it ends (`changes`)."""
    with _one:
        _bump()
        try:
            yield
        finally:
            _bump()
