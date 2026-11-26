"""The compositor -- the page itself (frontend/compositor/) -- as a caller of the `galaxia` interface (DESIGN.md, "The
end"; its plan's step 3): a principal of its own, as an app is one, over the page's own connection (api/page_socket.py),
each call checked and served by the one dispatcher an app's go through (calls.py's `serve`, capabilities.py's `check`).

    PRINCIPAL   who it is: Galaxia's own -- trusted as a first party app, asking every system capability -- bound to no
                instance of its own: a call of its is bound to one only where it names one ({id, gatherer}: any app's)
    SERVED      what it may call: the system tier's calls (definition.SYSTEM) but the page's own (`where` panel: an agent
                pane's ui.pane, which the page answers), and the public calls that need no instance (PUBLIC); any other
                refused (404), as a call the page makes not

The page's features move into first-party apps' frames one by one (Chat first): each ported, in the page, to talk only
through this connection's `galaxia` object -- the same calls a first-party panel makes -- before it moves into a frame,
which is then a change of transport, not a rewrite."""

from galaxia_interface import definition
from galaxia_interface.manifest import parse

from .capabilities import Principal

#: The public calls the compositor makes: those whose answer is no instance's (the rest are an instance's: an app's).
PUBLIC = ("agents.harnesses",)
#: Its manifest, as an app's is one: its name and label (what a refusal names it by), and every system capability.
MANIFEST = parse({"name": "compositor", "label": "The page", "version": "0",
                  "capabilities": {c: True for c in definition.SYSTEM_CAPABILITIES}})
SERVED = tuple(sorted({*(n for n, c in definition.SYSTEM.items() if c.where != definition.PANEL), *PUBLIC}))
PRINCIPAL = Principal("compositor", MANIFEST, first_party=True, instanced=False, serves=frozenset(SERVED))
