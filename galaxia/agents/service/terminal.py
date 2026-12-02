"""An agent's terminal (the view, DESIGN.md "Step 19b"): what it printed after a byte, from the ring the supervisor
holds of it (or its own, a terminal the agent service holds itself), through the runtime.

    output_after(registry, terminal, since, wait)   (those bytes, where they end, whether they start further back than
                                                    asked -- all that is kept --, its exit code or None), waiting up to
                                                    `wait` seconds for something; None: it has no terminal
"""

from typing import TYPE_CHECKING, Optional

from galaxia.utils.terminal.ptys import Printed

if TYPE_CHECKING:
    from galaxia.agents.runtime.registry import Sessions


def output_after(registry: "Sessions", terminal: str, since: int, wait: float = 0.0) -> Optional[Printed]:
    """A reading that starts over has a full screen drawn all again by its process (the registry's `redraw`), as what
    is kept may not hold all of it -- the one thing it asks: drawing changes nothing the view reports."""
    got = registry.output(terminal, since, wait)
    if got is not None and got[2]:
        registry.redraw(terminal)
    return got
