"""A context manager server per group, for the hooks behind the hook server (every harness's: proxy_hook.py's
subclasses), which serve many gatherers at once: each group gets a client of its own
(galaxia/agents/context/client/ag_client.py), started on its first request and kept. Within
it, the server runs each session's requests in a lane of its own (galaxia/agents/context/worker/), so a read
that waits for a background build (up to the policy's `sync_seconds`) holds up only its own session.

    ag_clients = AgClients(lambda group: AgClient("codex"))
    client = ag_clients.client(group)           # made the first time
    await ag_clients.close()                   # every server stopped
"""

from typing import Callable, Dict


class AgClients:
    """A server client per group, made on first use.

    Args:
        make: (group) -> a client: anything with `async request(op, body)`
            and `async stop()` (`ag_client.AgClient`).
    """

    def __init__(self, make: Callable):
        self.make = make
        self.by_group: Dict[str, object] = {}

    def client(self, group: str):
        client = self.by_group.get(group)
        if client is None:
            client = self.by_group[group] = self.make(group)
        return client

    async def close(self) -> None:
        for client in self.by_group.values():
            await client.stop()
        self.by_group.clear()
