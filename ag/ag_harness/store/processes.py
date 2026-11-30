"""Where ag's store's check of a recorded process was until step 20: galaxia/utils/processes/recorded.py now. Kept for
the processes started before the update: the agent service and the context server's ag servers import this lazily (an
agent's launch, a session's claim or hold), and between the pull and their restart would find nothing here. Nothing in
this tree imports it (tests/test_layers.py's UtilsTest). Delete it once the live platform has run the update's
restart (`galaxia restart --agents --context --hooks --web`): step 20's second part at the latest."""

from galaxia.utils.processes.recorded import identity  # noqa: F401 - the name it gave


def alive(pid, started):
    """Its own answer, as before: a process whose start can't be read is not that process (recorded.alive's False)."""
    from galaxia.utils.processes import recorded
    return recorded.alive(pid, started, start_unreadable=False)
